// interface SurveyEntry {
//   id: string
//   respondant: SurveyRespondant | null
//   responseDate: string | null
//   territorialAuthority: TerritorialAuthority | null
//   validated: boolean
// }
// interface SurveyRespondant {
//   firstname: string
//   id: string
//   lastname: string
// }

export default ({ $procedureApi, $supabase, $user }, inject) => {
  const id = process.env.SURVEY_ID || null
  const startDate = process.env.SURVEY_START_DATE
    ? new Date(process.env.SURVEY_START_DATE)
    : null
  const endDate = process.env.SURVEY_END_DATE
    ? new Date(process.env.SURVEY_END_DATE)
    : null
  const now = new Date()

  inject('survey', {
    active: (
      !!id &&
      !!startDate &&
      !!endDate &&
      now >= new Date(startDate) &&
      now < new Date(endDate)
    ),
    endDate,
    name: '',
    startDate,
    async init () {
      if (!id || this.initialized) {
        return
      }

      const { data, error } = await $supabase.from('surveys_survey')
        .select('name')
        .eq('id', id)
        .limit(1)
        .single()

      if (error) {
        return
      }

      this.name = data.name
      this.initialized = true
    },
    async getEntries ({ departmentCode }) {
      if (!this.initialized) {
        await this.init()
      }

      // const { data, error } = await $supabase.from('surveys_territorialauthorityvalidation')
      //   .select(`
      //     core_collectivite!inner (
      //       code_insee,
      //       id,
      //       siren
      //     ),
      //     id,
      //     is_validated,
      //     profiles!inner (
      //       firstname,
      //       lastname,
      //       user_id
      //     ),
      //     responded_at,
      //     survey_id
      //   `)
      //   .eq('survey_id', id)
      const data = []
      const error = null

      if (error) {
        throw error
      }

      const procedures = await $procedureApi.listForTerritorialAuthorities(
        data.map(d => d.core_collectivite.code_insee || d.core_collectivite.siren)
      )
      const proceduresByCode = {}
      const territorialAuthorityByCode = {}

      procedures.forEach((procedure) => {
        const code = procedure.territorialAuthority?.code

        if (!code) {
          return
        }
        if (code in proceduresByCode) {
          proceduresByCode[code].push(procedure)
        } else {
          proceduresByCode[code] = [procedure]
          territorialAuthorityByCode[code] = procedure.territorialAuthority
        }
      })

      return _fromApiSurveyEntries(data, {
        proceduresByCode,
        territorialAuthorityByCode
      })
    },
    getPatch (validate) {
      return validate
        ? {
            respondant: {
              firstname: $user.profile.firstname,
              id: $user.id,
              lastname: $user.profile.lastname
            },
            responseDate: new Date().toJSON(),
            validated: true
          }
        : {
            respondant: null,
            responseDate: null,
            validated: false
          }
    },
    async toggleEntry (entry, validate) {
      const patch = this.getPatch(validate)

      await $supabase.from('surveys_territorialauthorityvalidation')
        .update({
          is_validated: patch.validated,
          respondant_id: patch.respondant?.id || null,
          responded_at: patch.responseDate
        })
        .eq('id', entry.id)

      return {
        ...entry,
        ...patch
      }
    },
    async toggleEntries (entries, validate) {
      const patch = this.getPatch(validate)

      await $supabase.from('surveys_territorialauthorityvalidation')
        .update({
          is_validated: patch.validated,
          respondant_id: patch.respondant?.id || null,
          responded_at: patch.responseDate
        })
        .in('id', entries.map(({ id }) => id))

      return entries.map(entry => ({
        ...entry,
        ...patch
      }))
    }
  })
}

function _fromApiSurveyEntry (apiEntry, {
  proceduresByCode,
  territorialAuthorityByCode
}) {
  const code = apiEntry.core_collectivite.code_insee || apiEntry.core_collectivite.siren
  const procedures = proceduresByCode[code]
  const territorialAuthority = territorialAuthorityByCode[code]

  return {
    id: apiEntry.id,
    respondant: apiEntry.profiles
      ? {
          firstname: apiEntry.profiles.firstname,
          id: apiEntry.profiles.user_id,
          lastname: apiEntry.profiles.lastname
        }
      : null,
    responseDate: apiEntry.responded_at,
    territorialAuthority: {
      ...territorialAuthority,
      procedures
    },
    validated: apiEntry.is_validated
  }
}

function _fromApiSurveyEntries (apiEntries, {
  proceduresByCode,
  territorialAuthorityByCode
}) {
  return apiEntries.map(apiEntry =>
    _fromApiSurveyEntry(apiEntry, {
      proceduresByCode,
      territorialAuthorityByCode
    })
  )
}
