import { PROCEDURE_DOC_TYPE, PROCEDURE_TYPE } from '~/plugins/procedure'

export default ({ $djangoApi }, inject) => {
  const eventsTypesByDocumentType = {}

  async function getEventTypesByDocumentType (documentType) {
    if (!(documentType in eventsTypesByDocumentType)) {
      eventsTypesByDocumentType[documentType] = (await $djangoApi.get('/api-internes/types-evenement/', {
        document_type: (() => {
          switch (documentType) {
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
              return documentType
          }
        })()
      })).map((eventType, index) => ({
        ...eventType,
        order: index + 1
      }))
    }

    return eventsTypesByDocumentType[documentType]
  }

  inject('procedureEvent', {
    getTypes (docType) {
      if (!docType) {
        return []
      }
      if (docType.match(/i|h|m/)) {
        return getEventTypesByDocumentType(PROCEDURE_DOC_TYPE.PLU)
      }
      switch (docType) {
        case PROCEDURE_DOC_TYPE.PLU:
        case PROCEDURE_DOC_TYPE.POS:
          return getEventTypesByDocumentType(PROCEDURE_DOC_TYPE.PLU)
        case PROCEDURE_DOC_TYPE.SCOT:
        case PROCEDURE_DOC_TYPE.SD:
          return getEventTypesByDocumentType(PROCEDURE_DOC_TYPE.SCOT)
        case PROCEDURE_DOC_TYPE.CC:
          return getEventTypesByDocumentType(PROCEDURE_DOC_TYPE.CC)
        default:
          return []
      }
    }
  })
}

export function getLaunchEvent (eventType) {
  return [
    'Arrêté de lancement de la procédure',
    'Délibération de l\'Etablissement Public',
    'Délibération de l\'établissement public qui prescrit',
    'Délibération de prescription du conseil métropolitain',
    'Délibération de prescription du conseil municipal',
    'Délibération de prescription du conseil municipal ou communautaire',
    'Prescription'
  ].includes(eventType)
}

export function getProcedureEventsScope (procedure) {
  if (!procedure) {
    return 'aucun'
  }
  switch (procedure.type) {
    case PROCEDURE_TYPE.AMENDMENT:
      return procedure.startedBeforeHuwartLaw ? 'm' : 'mlh'
    case PROCEDURE_TYPE.COMPATIBILITY:
      return 'mc'
    case PROCEDURE_TYPE.DEVELOPMENT:
    case PROCEDURE_TYPE.REVISION:
      return `pp${
        procedure.towns.length > 1 && procedure.docType !== PROCEDURE_DOC_TYPE.CC ? 'i' : ''
      }${
        procedure.startedBeforeHuwartLaw ? '' : 'lh'
      }`
    case PROCEDURE_TYPE.SIMPLIFIED_AMENDMENT:
      return 'ms'
    case PROCEDURE_TYPE.SIMPLIFIED_OR_STREAMLINED_REVISION:
    case PROCEDURE_TYPE.SIMPLIFIED_REVISION:
    case PROCEDURE_TYPE.STREAMLINED_REVISION:
      return 'rms'
    case PROCEDURE_TYPE.UPDATE:
      return 'mj'
    default:
      return 'aucun'
  }
}
