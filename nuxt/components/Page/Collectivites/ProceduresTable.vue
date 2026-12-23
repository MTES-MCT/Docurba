<script>
import { mdiInformation } from '@mdi/js'
import { PROCEDURE_DOC_TYPE } from '~/plugins/procedure'

export default {
  props: {
    value: {
      default: () => [],
      type: Array
    }
  },
  data () {
    return {
      icons: {
        mdiInformation
      }
    }
  },
  computed: {
    selectionIsPlu () {
      return this.selection === PROCEDURE_DOC_TYPE.PLU
    }
  }
}
</script>

<template>
  <DUTable
    cols="5fr 7fr 2fr 5fr 7fr 5fr 5fr 3rem"
    top="94px"
  >
    <template #header>
      <DUTableCell>Statut</DUTableCell>
      <DUTableCell>
        Procédure
        <VIcon
          small
          title="Les procédures engagées avant le 26 mai 2026 sont antérieures à la loi Huwart"
        >
          {{ icons.mdiInformation }}
        </VIcon>
      </DUTableCell>
      <DUTableCell>N°</DUTableCell>
      <DUTableCell>Type de DU</DUTableCell>
      <DUTableCell>{{ selectionIsPlu ? 'Commune' : 'Collectivité porteuse' }}</DUTableCell>
      <DUTableCell>Prescrit le</DUTableCell>
      <DUTableCell>Approuvé le</DUTableCell>
      <DUTableCell />
    </template>
    <template #default>
      <template v-for="item in value">
        <PageCollectivitesProcedureRow
          :key="item.id"
          primary
          :value="item"
        />
        <PageCollectivitesProcedureRow
          v-for="secondaryItem in item.procedures"
          :key="secondaryItem.id"
          :value="secondaryItem"
        />
      </template>
    </template>
  </DUTable>
</template>
