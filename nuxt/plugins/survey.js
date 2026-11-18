import { orderBy } from 'lodash'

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

export default ({ $djangoApi, $procedureApi, $supabase, $territorialAuthorityApi, $user }, inject) => {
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

      // Get api entries
      const apiEntries = await $djangoApi.get('/api-internes/enquetes-validations/', {
        departement: departmentCode
      })
      // Get procedures & profiles
      const [procedures, { data: apiRespondants }] = await Promise.all([
        $procedureApi.listForTerritorialAuthorities(
          apiEntries.map(apiEntry =>
            apiEntry.territorial_authority.codeInsee ||
            apiEntry.territorial_authority.siren
          )
        ),
        $supabase.from('profiles')
          .select(`
            firstname,
            lastname,
            user_id
          `)
          .in('user_id', apiEntries.map(({ respondant }) => respondant).filter(Boolean))
      ])
      const proceduresByCode = {}
      const respondantById = Object.fromEntries(apiRespondants.map(apiRespondant => [
        apiRespondant.user_id,
        {
          firstname: apiRespondant.firstname,
          id: apiRespondant.user_id,
          lastname: apiRespondant.lastname
        }
      ]))
      const territorialAuthorityByCode = {}

      // Filter procedures by status & group by territorial authority
      procedures.forEach((procedure) => {
        if (!['En cours', 'Approuvé', 'Opposable'].includes(procedure.status)) {
          return
        }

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

      // Get territorial authorities with no procedures
      const territorialAuthorities = await $territorialAuthorityApi.list({
        codes: apiEntries.map(apiEntry =>
          apiEntry.territorial_authority.codeInsee ||
          apiEntry.territorial_authority.siren
        ).filter(code => !territorialAuthorityByCode[code])
      })

      territorialAuthorities.forEach((territorialAuthority) => {
        territorialAuthorityByCode[territorialAuthority.code] = territorialAuthority
      })

      return _fromApiSurveyEntries(apiEntries, {
        proceduresByCode,
        respondantById,
        territorialAuthorityByCode
      })
    },
    getRespondant () {
      return {
        firstname: $user.profile.firstname,
        id: $user.id,
        lastname: $user.profile.lastname
      }
    },
    async toggleEntry (entry, validate) {
      const apiPatch = await $djangoApi.patch(`/api-internes/enquetes-validations/${entry.id}/`, {
        validated: validate
      })

      return {
        ...entry,
        respondant: apiPatch.validated ? this.getRespondant() : null,
        responseDate: apiPatch.responded_at,
        validated: apiPatch.validated
      }
    },
    async toggleEntries (entries, validate) {
      if (!entries.length) {
        return entries
      }

      const apiPatches = await $djangoApi.patch(
        `/api-internes/enquetes-validations/${validate ? '' : 'un'}validate_bulk/`,
        { ids: entries.map(({ id }) => id) }
      )

      if (apiPatches.length !== entries.length) {
        return entries
      }

      const respondant = validate ? this.getRespondant() : null

      return entries.map((entry, index) => ({
        ...entry,
        respondant,
        responseDate: apiPatches[index].responded_at,
        validated: apiPatches[index].validated
      }))
    }
  })
}

function _fromApiSurveyEntry (apiEntry, {
  proceduresByCode,
  respondantById,
  territorialAuthorityByCode
}) {
  const code = apiEntry.territorial_authority.codeInsee || apiEntry.territorial_authority.siren
  const procedures = proceduresByCode[code] || []
  const respondant = (apiEntry.respondant && respondantById[apiEntry.respondant]) || null
  const territorialAuthority = territorialAuthorityByCode[code]

  return {
    id: String(apiEntry.id),
    respondant,
    responseDate: apiEntry.responded_at,
    territorialAuthority: {
      ...territorialAuthority,
      procedures
    },
    validated: apiEntry.validated
  }
}

function _fromApiSurveyEntries (apiEntries, {
  proceduresByCode,
  respondantById,
  territorialAuthorityByCode
}) {
  return orderBy(apiEntries.map(apiEntry =>
    _fromApiSurveyEntry(apiEntry, {
      proceduresByCode,
      respondantById,
      territorialAuthorityByCode
    })
  ), [
    ({ territorialAuthority }) =>
      territorialAuthority.intermunicipalityCode ||
      territorialAuthority.type === 'COMD'
        ? 2
        : 1,
    ({ territorialAuthority }) => territorialAuthority.code
  ])
}
