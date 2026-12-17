<script>
import { mdiArrowRight } from '@mdi/js'
import { displayDate } from '~/plugins/utils'

export default {
  props: {
    value: {
      default: () => ({}),
      type: Object
    }
  },
  data () {
    return {
      icons: {
        mdiArrowRight
      }
    }
  },
  computed: {
    displayedApprovalDate () {
      return this.value.approvalDate
        ? displayDate(this.value.approvalDate)
        : ''
    },
    displayedPrescriptionDate () {
      return this.value.prescriptionDate
        ? displayDate(this.value.prescriptionDate)
        : ''
    }
  }
}
</script>

<template>
  <DUCard :to="`/frise/${value.id}`">
    <DUGroup
      start
      xxs
    >
      <DUHeading
        ellipsis
        :level="4"
        strong
        :title="value.name"
      >
        {{ value.name }}
      </DUHeading>
      <DUList sm>
        <li v-if="value.prescriptionDate">
          Prescrit le {{ displayedPrescriptionDate }}
        </li>
        <li v-if="value.approvalDate">
          Approuvé le {{ displayedApprovalDate }}
        </li>
        <li v-if="!value.prescriptionDate || !value.approvalDate">
          &nbsp;
        </li>
        <li v-if="!value.prescriptionDate && !value.approvalDate">
          &nbsp;
        </li>
      </DUList>
    </DUGroup>
    <DUGroup
      v-if="value.topics.length"
      start
      xxs
    >
      <DUGroup
        horizontal
        xs
      >
        <DUHeading :level="5">
          Objet
        </DUHeading>
        <DUTag
          v-for="topic, index in value.topics"
          :key="index"
          :title="topic.comment"
        >
          {{ topic.name }}
        </DUTag>
      </DUGroup>
    </DUGroup>
  </DUCard>
</template>
