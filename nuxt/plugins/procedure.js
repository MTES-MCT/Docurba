import { orderBy } from 'lodash'
import { toQueries } from '~/plugins/django-api'

// interface Procedure {
//   approvalDate: string | null
//   comment: string | null
//   creationDate: string | null
//   docType: ProcedureDocType
//   id: string
//   lastEvent: ProcedureEvent | null
//   lastImpactfulEvent: ProcedureEvent | null
//   lastUpdateDate: string | null
//   name: string
//   number: string | null
//   ownerId: string | null
//   parentId: string | null
//   projectId: string | null
//   prescriptionDate: string | null
//   privateComment: string | null
//   procedures: Omit<Procedure, 'procedures'>[]
//   shareable: boolean
//   startedBeforeHuwartLaw: boolean
//   status: ProcedureStatus | null
//   sudocuhComment: string | null
//   sudocuhId: string | null
//   territorialAuthority: Omit<TerritorialAuthority, 'towns'> | null
//   topics: ProcedureTopic[]
//   towns: Municipality[]
//   type: ProcedureType
//   zoneName: string
// }
// enum ProcedureDocType {
//   CC = 'cc',
//   PLU = 'plu',
//   PLUi = 'plui',
//   PLUiH = 'pluih',
//   PLUiS = 'pluis',
//   PLUiSH = 'pluish',
//   PLUiSHM = 'pluishm',
//   PLUiSM = 'pluism',
//   POS = 'pos',
//   SCoT = 'scot',
//   SD = 'sd',
// }
export const PROCEDURE_DOC_TYPE = {
  CC: 'cc',
  PLU: 'plu',
  PLUI: 'plui',
  PLUIH: 'pluih',
  PLUIHM: 'pluihm',
  PLUIM: 'pluim',
  PLUIS: 'pluis',
  PLUISH: 'pluish',
  PLUISHM: 'pluishm',
  PLUISM: 'pluism',
  POS: 'pos',
  SCOT: 'scot',
  SD: 'sd'
}
// interface ProcedureEvent {
//   date: string
//   id: string
//   name: string
// }
// enum ProcedureStatus {
//   Abandoned = 'abandoned',
//   Approved = 'approved',
//   Canceled = 'canceled',
//   InPlanning = 'in-planning',
//   InProgress = 'in-progress',
//   Obsolete = 'obsolete',
//   Opposable = 'opposable',
//   Previous = 'previous',
//   Repealed = 'repealed',
// }
export const PROCEDURE_STATUS = {
  ABANDONED: 'abandoned',
  APPROVED: 'approved',
  CANCELED: 'canceled',
  IN_PLANNING: 'in-planning',
  IN_PROGRESS: 'in-progress',
  OBSOLETE: 'obsolete',
  OPPOSABLE: 'opposable',
  PREVIOUS: 'previous',
  REPEALED: 'repealed'
}
// interface ProcedureTopic {
//   comment: string | null
//   name: ProcedureTopicName
// }
// enum ProcedureTopicName {
//   Coastline = 'coastline',
//   ENR = 'enr',
//   ForestFire = 'forest-fire',
//   Other = 'other',
//   ZAN = 'zan',
// }
export const PROCEDURE_TOPIC_NAME = {
  COASTLINE: 'coastline',
  ENR: 'enr',
  FOREST_FIRE: 'forest-fire',
  OTHER: 'other',
  ZAN: 'zan'
}
// enum ProcedureType {
//   Amendment = 'amendment',
//   Compatibility = 'compatibility',
//   Development = 'development',
//   Revision = 'revision',
//   SimplifiedAmendment = 'simplified-amendment',
//   SimplifiedOrStreamlinedRevision = 'simplified-or-streamlined-revision',
//   SimplifiedRevision = 'simplified-revision',
//   StreamlinedRevision = 'streamlined-revision',
//   Unknown = 'unknown',
//   Update = 'update',
// }
export const PROCEDURE_TYPE = {
  AMENDMENT: 'amendment',
  COMPATIBILITY: 'compatibility',
  DEVELOPMENT: 'development',
  REVISION: 'revision',
  SIMPLIFIED_AMENDMENT: 'simplified-amendment',
  SIMPLIFIED_OR_STREAMLINED_REVISION: 'simplified-or-streamlined-revision',
  SIMPLIFIED_REVISION: 'simplified-revision',
  STREAMLINED_REVISION: 'streamlined-revision',
  UNKNOWN: 'unknown',
  UPDATE: 'update'
}

export default ({ $djangoApi }, inject) => {
  inject('procedureApi', {
    create (params) {
      return $djangoApi.post('/api-internes/procedures/', Object.fromEntries([
        ['collectiviteCode', params.territorialAuthorityCode],
        ['docType', params.docType && _toApiDocType(params.docType)],
        ['nameComplement', params.nameDetails],
        ['number', params.number],
        ['otherTopicComment', params.otherTopicComment],
        ['parentId', params.parentId],
        ['perimetreCodes', params.townCodes],
        ['startedBeforeHuwartLaw', params.startedBeforeHuwartLaw],
        ['topicsList', params.topicNames && params.topicNames.map(_toApiTopicName)],
        ['type', params.type && _toApiType(params.type)]
      ].filter(([_, value]) => value !== undefined)))
    },
    get (id, params) {
      return getProcedure($djangoApi, id, params)
    },
    getName (params) {
      return $djangoApi.get('/api-internes/procedures/compute-name', Object.fromEntries([
        ['collectiviteCode', params.territorialAuthorityCode],
        ['customZoneName', params.customZoneName],
        ['docType', params.docType && _toApiDocType(params.docType)],
        ['nameComplement', params.nameDetails],
        ['number', params.number],
        ['parentId', params.parentId],
        ['perimetreCodes', params.townCodes],
        ['type', params.type && _toApiType(params.type)]
      ].filter(([_, value]) => value !== undefined)))
    },
    list (params) {
      return listProcedures($djangoApi, params)
    }
  })
}

export function displayProcedureDocType (docType) {
  switch (docType) {
    case PROCEDURE_DOC_TYPE.CC:
      return 'CC'
    case PROCEDURE_DOC_TYPE.PLU:
      return 'PLU'
    case PROCEDURE_DOC_TYPE.PLUI:
      return 'PLUi'
    case PROCEDURE_DOC_TYPE.PLUIH:
      return 'PLUiH'
    case PROCEDURE_DOC_TYPE.PLUIHM:
      return 'PLUiHM'
    case PROCEDURE_DOC_TYPE.PLUIM:
      return 'PLUiM'
    case PROCEDURE_DOC_TYPE.PLUIS:
      return 'PLUiS'
    case PROCEDURE_DOC_TYPE.PLUISH:
      return 'PLUiSH'
    case PROCEDURE_DOC_TYPE.PLUISHM:
      return 'PLUiSHM'
    case PROCEDURE_DOC_TYPE.PLUISM:
      return 'PLUiSM'
    case PROCEDURE_DOC_TYPE.POS:
      return 'POS'
    case PROCEDURE_DOC_TYPE.SCOT:
      return 'SCoT'
    case PROCEDURE_DOC_TYPE.SD:
      return 'SD'
    default:
      return ''
  }
}

export function displayProcedureStatus (status) {
  switch (status) {
    case PROCEDURE_STATUS.IN_PLANNING:
      return 'En projet'
    case PROCEDURE_STATUS.IN_PROGRESS:
      return 'En cours'
    case PROCEDURE_STATUS.APPROVED:
      return 'Approuvé'
    case PROCEDURE_STATUS.OPPOSABLE:
      return 'Opposable'
    case PROCEDURE_STATUS.PREVIOUS:
      return 'Précédent'
    case PROCEDURE_STATUS.ABANDONED:
      return 'Abandonné'
    case PROCEDURE_STATUS.CANCELED:
      return 'Annulé'
    case PROCEDURE_STATUS.REPEALED:
      return 'Abrogé'
    case PROCEDURE_STATUS.OBSOLETE:
      return 'Caduc'
    default:
      return ''
  }
}

export function displayProcedureTopicName (name) {
  switch (name) {
    case PROCEDURE_TOPIC_NAME.COASTLINE:
      return 'Trait de côte'
    case PROCEDURE_TOPIC_NAME.ENR:
      return 'Zones d\'accélération ENR'
    case PROCEDURE_TOPIC_NAME.FOREST_FIRE:
      return 'Feu de forêt'
    case PROCEDURE_TOPIC_NAME.OTHER:
      return 'Autre'
    case PROCEDURE_TOPIC_NAME.ZAN:
      return 'Trajectoire ZAN'
    default:
      return name
  }
}

export function displayProcedureType (type) {
  switch (type) {
    case PROCEDURE_TYPE.DEVELOPMENT:
      return 'Élaboration'
    case PROCEDURE_TYPE.UPDATE:
      return 'Mise à jour'
    case PROCEDURE_TYPE.COMPATIBILITY:
      return 'Mise en compatibilité'
    case PROCEDURE_TYPE.AMENDMENT:
      return 'Modification'
    case PROCEDURE_TYPE.SIMPLIFIED_AMENDMENT:
      return 'Modification simplifiée'
    case PROCEDURE_TYPE.REVISION:
      return 'Révision'
    case PROCEDURE_TYPE.STREAMLINED_REVISION:
      return 'Révision allégée (ou RMS)'
    case PROCEDURE_TYPE.SIMPLIFIED_OR_STREAMLINED_REVISION:
      return 'Révision à modalité simplifiée ou Révision allégée'
    case PROCEDURE_TYPE.SIMPLIFIED_REVISION:
      return 'Révision simplifiée'
    default:
      return ''
  }
}

export async function getProcedure (api, id, params = {}) {
  const procedures = await listProcedures(api, {
    ...params,
    ids: [id]
  })

  return procedures[0] ?? null
}

export async function listProcedures (api, params) {
  const apiParams = _toApiParams(params)
  const queries = []

  if (!params.ids && !params.territorialAuthorityCodes) {
    queries.push(api.get('/api-internes/procedures/', apiParams))
  } else {
    const toProceduresQueries = (key, apiKey) => toQueries({
      apiKey,
      apiParams,
      get: apiParams => api.get('/api-internes/procedures/', apiParams),
      key,
      params
    })

    queries.push(
      ...toProceduresQueries('ids', 'id'),
      ...toProceduresQueries('territorialAuthorityCodes', 'collectivites_codes')
    )
  }

  return _fromApiValues((await Promise.all(queries)).flat())
}

function _fromApiDocType (apiDocType) {
  switch (apiDocType) {
    case 'CC':
      return PROCEDURE_DOC_TYPE.CC
    case 'PLU':
      return PROCEDURE_DOC_TYPE.PLU
    case 'PLUi':
      return PROCEDURE_DOC_TYPE.PLUI
    case 'PLUiH':
      return PROCEDURE_DOC_TYPE.PLUIH
    case 'PLUiHM':
      return PROCEDURE_DOC_TYPE.PLUIHM
    case 'PLUiM':
      return PROCEDURE_DOC_TYPE.PLUIM
    case 'PLUiS':
      return PROCEDURE_DOC_TYPE.PLUIS
    case 'PLUiSH':
      return PROCEDURE_DOC_TYPE.PLUISH
    case 'PLUiSHM':
      return PROCEDURE_DOC_TYPE.PLUISHM
    case 'PLUiSM':
      return PROCEDURE_DOC_TYPE.PLUISM
    case 'POS':
      return PROCEDURE_DOC_TYPE.POS
    case 'SCOT':
      return PROCEDURE_DOC_TYPE.SCOT
    case 'SD':
      return PROCEDURE_DOC_TYPE.SD
    default:
      return null
  }
}

function _fromApiEvent (apiEvent) {
  return apiEvent
    ? {
        date: apiEvent.dateEvenement,
        id: apiEvent.id,
        name: apiEvent.name
      }
    : null
}

function _fromApiStatus (apiStatus, apiValue) {
  switch (apiStatus) {
    case 'abandon':
      return PROCEDURE_STATUS.ABANDONED
    case 'abroge':
      return PROCEDURE_STATUS.REPEALED
    case 'annule':
      return PROCEDURE_STATUS.CANCELED
    case 'approuve':
      return PROCEDURE_STATUS.APPROVED
    case 'caduc':
      return PROCEDURE_STATUS.OBSOLETE
    case 'en cours':
      return PROCEDURE_STATUS.IN_PROGRESS
    case 'en projet':
      return PROCEDURE_STATUS.IN_PLANNING
    case 'opposable':
      return apiValue.perimetre.every(apiTown => apiTown.is_opposable === 'True')
        ? PROCEDURE_STATUS.OPPOSABLE
        : PROCEDURE_STATUS.PREVIOUS
    default:
      return null
  }
}

function _fromApiTerritorialAuthority (apiTerritorialAuthority) {
  return apiTerritorialAuthority
    ? {
        code: apiTerritorialAuthority.codeInsee || apiTerritorialAuthority.siren,
        departmentCode: apiTerritorialAuthority.departementCode,
        inseeCode: apiTerritorialAuthority.codeInsee,
        intermunicipalityCode: apiTerritorialAuthority.intercommunaliteCode,
        name: apiTerritorialAuthority.intitule,
        regionCode: apiTerritorialAuthority.regionCode,
        sirenCode: apiTerritorialAuthority.siren,
        type: apiTerritorialAuthority.type
      }
    : null
}

function _fromApiTopicName (apiTopicName) {
  switch (apiTopicName) {
    case 'coastline':
      return PROCEDURE_TOPIC_NAME.COASTLINE
    case 'enr':
      return PROCEDURE_TOPIC_NAME.ENR
    case 'forest_fire':
      return PROCEDURE_TOPIC_NAME.FOREST_FIRE
    case 'other':
      return PROCEDURE_TOPIC_NAME.OTHER
    case 'zan':
      return PROCEDURE_TOPIC_NAME.ZAN
    default:
      return apiTopicName
  }
}

function _fromApiTowns (apiTowns) {
  return apiTowns.map(apiTown => ({
    code: apiTown.code,
    departmentCode: apiTown.departementCode,
    intermunicipalityCode: apiTown.intercommunaliteCode,
    name: apiTown.intitule,
    regionCode: apiTown.regionCode,
    type: apiTown.type
  }))
}

function _fromApiType (apiType) {
  switch (apiType) {
    case 'Elaboration':
      return PROCEDURE_TYPE.DEVELOPMENT
    case 'Mise en compatibilité':
      return PROCEDURE_TYPE.COMPATIBILITY
    case 'Mise à jour':
      return PROCEDURE_TYPE.UPDATE
    case 'Modification':
      return PROCEDURE_TYPE.AMENDMENT
    case 'Modification simplifiée':
      return PROCEDURE_TYPE.SIMPLIFIED_AMENDMENT
    case 'Révision':
      return PROCEDURE_TYPE.REVISION
    case 'Révision allégée (ou RMS)':
      return PROCEDURE_TYPE.STREAMLINED_REVISION
    case 'Révision simplifiée':
      return PROCEDURE_TYPE.SIMPLIFIED_REVISION
    case 'Révision à modalité simplifiée ou Révision allégée':
      return PROCEDURE_TYPE.SIMPLIFIED_OR_STREAMLINED_REVISION
    default:
      return PROCEDURE_TYPE.UNKNOWN
  }
}

function _fromApiValue (apiValue) {
  return {
    approvalDate: apiValue.approvalDate,
    comment: apiValue.comment,
    creationDate: apiValue.createdAt,
    docType: _fromApiDocType(apiValue.docType),
    id: apiValue.id,
    lastEvent: _fromApiEvent(apiValue.lastEvent),
    lastImpactfulEvent: _fromApiEvent(apiValue.lastImpactfulEvent),
    lastUpdateDate: apiValue.LastUpdatedAt,
    name: apiValue.name,
    number: apiValue.number,
    ownerId: apiValue.ownerId,
    parentId: apiValue.parentId,
    projectId: apiValue.projectId,
    prescriptionDate: apiValue.prescriptionDate,
    privateComment: apiValue.commentDGD,
    shareable: !!apiValue.shareable,
    startedBeforeHuwartLaw: !!apiValue.startedBeforeHuwartLaw,
    status: _fromApiStatus(apiValue.status, apiValue),
    sudocuhComment: apiValue.commentFromSudocuh,
    sudocuhId: apiValue.fromSudocuhID,
    territorialAuthority: _fromApiTerritorialAuthority(apiValue.collectivite_porteuse),
    topics: apiValue.topics.map(apiTopic => ({
      comment: apiTopic.comment,
      name: _fromApiTopicName(apiTopic.name)
    })),
    towns: _fromApiTowns(apiValue.perimetre),
    type: _fromApiType(apiValue.type),
    zoneName: apiValue.zoneName
  }
}

function _fromApiValues (apiValues) {
  const procedures = []
  const procedureIndexById = {}
  const apiSecondaryValues = []

  apiValues.forEach((apiValue) => {
    if (apiValue.parentId) {
      apiSecondaryValues.push(apiValue)

      return
    }

    const procedure = _fromApiValue(apiValue)
    procedureIndexById[procedure.id] = procedures.length
    procedures.push({
      ...procedure,
      procedures: []
    })
  })
  apiSecondaryValues.forEach((apiValue) => {
    const procedure = _fromApiValue(apiValue)
    const parentProcedure = procedures[procedureIndexById[procedure.parentId]]

    if (!parentProcedure) {
      return
    }

    parentProcedure.procedures.push(procedure)
  })

  return orderBy(procedures.map(procedure => ({
    ...procedure,
    procedures: orderBy(procedure.procedures, [
      ({ prescriptionDate }) => prescriptionDate || '0000-00-00',
      ({ lastUpdateDate }) => lastUpdateDate || '0000-00-00',
      ({ approvalDate }) => approvalDate || '0000-00-00'
    ], ['desc', 'desc', 'desc'])
  })), [
    ({ status }) => {
      switch (status) {
        case PROCEDURE_STATUS.IN_PLANNING:
          return 1
        case PROCEDURE_STATUS.IN_PROGRESS:
          return 2
        case PROCEDURE_STATUS.OPPOSABLE:
          return 3
        default:
          return 4
      }
    },
    ({ prescriptionDate }) => prescriptionDate || '0000-00-00',
    ({ lastUpdateDate }) => lastUpdateDate || '0000-00-00',
    ({ approvalDate }) => approvalDate || '0000-00-00'
  ], ['asc', 'desc', 'desc', 'desc'])
}

function _toApiDocType (docType) {
  switch (docType) {
    case PROCEDURE_DOC_TYPE.CC:
      return 'CC'
    case PROCEDURE_DOC_TYPE.PLU:
      return 'PLU'
    case PROCEDURE_DOC_TYPE.PLUI:
      return 'PLUi'
    case PROCEDURE_DOC_TYPE.PLUIH:
      return 'PLUiH'
    case PROCEDURE_DOC_TYPE.PLUIHM:
      return 'PLUiHM'
    case PROCEDURE_DOC_TYPE.PLUIM:
      return 'PLUiM'
    case PROCEDURE_DOC_TYPE.PLUIS:
      return 'PLUiS'
    case PROCEDURE_DOC_TYPE.PLUISH:
      return 'PLUiSH'
    case PROCEDURE_DOC_TYPE.PLUISHM:
      return 'PLUiSHM'
    case PROCEDURE_DOC_TYPE.PLUISM:
      return 'PLUiSM'
    case PROCEDURE_DOC_TYPE.POS:
      return 'POS'
    case PROCEDURE_DOC_TYPE.SCOT:
      return 'SCOT'
    case PROCEDURE_DOC_TYPE.SD:
      return 'SD'
    default:
      return null
  }
}

function _toApiParams (params) {
  return Object.fromEntries([
    ['departement', params.departmentCode],
    ['is_principale', params.primary],
    ['status', params.statuses?.map(_toApiStatus)]
  ].filter(([_, value]) => value !== undefined))
}

function _toApiStatus (status) {
  switch (status) {
    case PROCEDURE_STATUS.ABANDONED:
      return 'abandon'
    case PROCEDURE_STATUS.APPROVED:
      return 'approuve'
    case PROCEDURE_STATUS.CANCELED:
      return 'annule'
    case PROCEDURE_STATUS.IN_PLANNING:
      return 'en projet'
    case PROCEDURE_STATUS.IN_PROGRESS:
      return 'en cours'
    case PROCEDURE_STATUS.OBSOLETE:
      return 'caduc'
    case PROCEDURE_STATUS.OPPOSABLE:
    case PROCEDURE_STATUS.PREVIOUS:
      return 'opposable'
    case PROCEDURE_STATUS.REPEALED:
      return 'abroge'
    default:
      return null
  }
}

function _toApiTopicName (topicName) {
  switch (topicName) {
    case PROCEDURE_TOPIC_NAME.COASTLINE:
      return 'coastline'
    case PROCEDURE_TOPIC_NAME.ENR:
      return 'enr'
    case PROCEDURE_TOPIC_NAME.FOREST_FIRE:
      return 'forest_fire'
    case PROCEDURE_TOPIC_NAME.OTHER:
      return 'other'
    case PROCEDURE_TOPIC_NAME.ZAN:
      return 'zan'
    default:
      return topicName
  }
}

function _toApiType (apiType) {
  switch (apiType) {
    case PROCEDURE_TYPE.AMENDMENT:
      return 'Modification'
    case PROCEDURE_TYPE.COMPATIBILITY:
      return 'Mise en compatibilité'
    case PROCEDURE_TYPE.DEVELOPMENT:
      return 'Elaboration'
    case PROCEDURE_TYPE.REVISION:
      return 'Révision'
    case PROCEDURE_TYPE.SIMPLIFIED_AMENDMENT:
      return 'Modification simplifiée'
    case PROCEDURE_TYPE.SIMPLIFIED_OR_STREAMLINED_REVISION:
      return 'Révision à modalité simplifiée ou Révision allégée'
    case PROCEDURE_TYPE.SIMPLIFIED_REVISION:
      return 'Révision simplifiée'
    case PROCEDURE_TYPE.STREAMLINED_REVISION:
      return 'Révision allégée (ou RMS)'
    case PROCEDURE_TYPE.UPDATE:
      return 'Mise à jour'
    default:
      return ''
  }
}
