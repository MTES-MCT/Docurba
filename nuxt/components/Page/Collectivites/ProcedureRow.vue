<script>
import { mdiArrowRight, mdiSubdirectoryArrowRight } from '@mdi/js'
import { displayProcedureDocType, displayProcedureType } from '~/plugins/procedure'
import { displayDate } from '~/plugins/utils'

export default {
  props: {
    primary: {
      default: false,
      type: Boolean
    },
    value: {
      default: () => ({}),
      type: Object
    }
  },
  data () {
    return {
      icons: {
        mdiArrowRight,
        mdiSubdirectoryArrowRight
      }
    }
  },
  computed: {
    displayedApprovalDate () {
      return this.value.approvalDate
        ? displayDate(this.value.approvalDate)
        : ''
    },
    displayedDocType () {
      return displayProcedureDocType(this.value.docType)
    },
    displayedPrescriptionDate () {
      return this.value.prescriptionDate
        ? displayDate(this.value.prescriptionDate)
        : ''
    },
    displayedType () {
      return displayProcedureType(this.value.type)
    }
  }
}
</script>

<template>
  <DUTableRow
    :primary="primary"
    :title="value.name"
    :to="`/frise/${value.id}`"
  >
    <DUTableCell>
      <ProcedureStatus
        v-if="value.status"
        :value="value.status"
      />
    </DUTableCell>
    <DUTableCell :primary="primary">
      <VIcon
        v-if="!primary"
        small
      >
        {{ icons.mdiSubdirectoryArrowRight }}
      </VIcon>
      {{ displayedType }}
    </DUTableCell>
    <DUTableCell>
      {{ value.number }}
    </DUTableCell>
    <DUTableCell>
      <DUTag sm>
        {{ displayedDocType }}
      </DUTag>
    </DUTableCell>
    <DUTableCell>
      {{
        value.territorialAuthority
          ? value.territorialAuthority.name
          : ''
      }}
    </DUTableCell>
    <DUTableCell>
      {{ displayedPrescriptionDate }}
    </DUTableCell>
    <DUTableCell>
      {{ displayedApprovalDate }}
    </DUTableCell>
    <DUTableCell link>
      <VIcon small>
        {{ icons.mdiArrowRight }}
      </VIcon>
    </DUTableCell>
  </DUTableRow>
</template>
