// interface TerritorialAuthority {
//   code: string
//   departmentCode: string
//   groups: TerritorialAuthority[]
//   inseeCode: string
//   intermunicipalityCode: string
//   lowerMembers: TerritorialAuthority[]
//   members: TerritorialAuthority[]
//   name: string
//   regionCode: string
//   sirenCode: string
//   type: string
// }

export default ({ $djangoApi }, inject) => {
  inject('territorialAuthorityApi', {
    get (code, params) {
      return getTerritorialAuthority($djangoApi, code, params)
    },
    list (params) {
      return listTerritorialAuthorities($djangoApi, params)
    }
  })
}

export function displayTerritorialAuthorityCode (territorialAuthority) {
  if (!territorialAuthority) {
    return ''
  }
  if (territorialAuthority.inseeCode) {
    return `Code INSEE ${territorialAuthority.inseeCode}`
  }

  const firstGroupSize = territorialAuthority.sirenCode.length % 3

  return `SIREN ${[
    territorialAuthority.sirenCode.slice(0, firstGroupSize),
    ...territorialAuthority.sirenCode.slice(firstGroupSize).match(/.{1,3}/g) ?? []
  ].join(' ')}`
}

export async function getTerritorialAuthority (api, code, params) {
  const territorialAuthorities = await listTerritorialAuthorities(api, {
    codes: [code],
    ...params
  })

  return territorialAuthorities[0] ?? null
}

export async function listTerritorialAuthorities (api, params) {
  const apiParams = _toApiTerritorialAuthorityParams(params)
  const inseeCodes = []
  const queries = []
  const sirenCodes = []

  if (!('codes' in params)) {
    return _fromApiTerritorialAuthorities(
      await api.get('/api-internes/collectivites/', apiParams)
    )
  }

  params.codes.forEach((code) => {
    (code.length > 5 ? sirenCodes : inseeCodes).push(code)
  })

  if (inseeCodes.length) {
    if (inseeCodes.length < 100) {
      queries.push(api.get('/api-internes/collectivites/', {
        ...apiParams,
        codes_insee: inseeCodes
      }))
    } else {
      for (let i = 0; i < inseeCodes.length; i += 100) {
        queries.push(api.get('/api-internes/collectivites/', {
          ...apiParams,
          codes_insee: inseeCodes.slice(i, i + 100)
        }))
      }
    }
  }
  if (sirenCodes.length) {
    if (sirenCodes.length < 100) {
      queries.push(api.get('/api-internes/collectivites/', {
        ...apiParams,
        codes_siren: sirenCodes
      }))
    } else {
      for (let i = 0; i < sirenCodes.length; i += 100) {
        queries.push(api.get('/api-internes/collectivites/', {
          ...apiParams,
          codes_siren: sirenCodes.slice(i, i + 100)
        }))
      }
    }
  }

  return _fromApiTerritorialAuthorities((await Promise.all(queries)).flat())
}

function _fromApiTerritorialAuthority (apiTerritorialAuthority) {
  return {
    code: apiTerritorialAuthority.codeInsee || apiTerritorialAuthority.siren,
    departmentCode: apiTerritorialAuthority.departementCode,
    groups: apiTerritorialAuthority.groupes?.map(_fromApiTerritorialAuthority) ?? [],
    inseeCode: apiTerritorialAuthority.codeInsee,
    intermunicipalityCode: apiTerritorialAuthority.intercommunaliteCode,
    lowerMembers: apiTerritorialAuthority.membres_niveaux_inferieurs?.map(_fromApiTerritorialAuthority) ?? [],
    members: apiTerritorialAuthority.membres?.map(_fromApiTerritorialAuthority) ?? [],
    name: apiTerritorialAuthority.intitule,
    regionCode: apiTerritorialAuthority.regionCode,
    sirenCode: apiTerritorialAuthority.siren,
    type: apiTerritorialAuthority.type
  }
}

function _fromApiTerritorialAuthorities (apiTerritorialAuthorities) {
  return apiTerritorialAuthorities.map(_fromApiTerritorialAuthority).sort((a, b) => {
    const aCode = Number(a.code)
    const bCode = Number(b.code)

    return aCode === bCode ? 0 : aCode > bCode ? 1 : -1
  })
}

function _toApiTerritorialAuthorityParams (params) {
  return {
    avec_groupements: params.includeGroups,
    avec_groupements_niveaux_superieurs: params.includeHigherGroups,
    avec_membres: params.includeMembers,
    avec_membres_niveaux_inferieurs: params.includeLowerMembers,
    code_departement: params.departmentCode
  }
}
