<script>
import { displayProcedureTopicName } from '~/plugins/procedure'

export default {
  props: {
    value: {
      required: true,
      type: Object
    }
  },
  computed: {
    label () {
      return displayProcedureTopicName(this.value.name)
    },
    title () {
      return this.value.comment || undefined
    }
  }
}
</script>

<template>
  <div
    class="du-procedure-topic"
    :title="title"
  >
    {{ label }}
  </div>
</template>

<style>
.du-procedure-topic {
  border-radius: .75rem;
  box-shadow: inset 0 0 0 .0625rem #2196f3;
  color: #2196f3;
  font-size: .75rem;
  line-height: 1.25rem;
  padding: .125rem .5rem;
  white-space: nowrap;
  width: fit-content;
}
</style>
