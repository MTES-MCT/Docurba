<template>
  <v-autocomplete
    v-model="model"
    :readonly="readonly"
    :items="regions"
    item-text="name"
    return-object
    filled
    :error-messages="errorMessages"
    placeholder="Territoire"
    :label="label"
  />
</template>

<script>
import regions from '@/assets/data/Regions.json'
export default {
  props: {
    value: {
      type: [String, Object],
      default: null
    },
    label: {
      type: String,
      default: ''
    },
    readonly: {
      default: false,
      type: Boolean
    },
    errorMessages: {
      type: Array,
      default: () => []
    }
  },
  data () {
    return {
      regions
    }
  },
  computed: {
    model: {
      get () {
        return typeof this.value === 'string'
          ? this.regions.find(({ code }) => code === this.value)
          : this.value
      },
      set (value) {
        this.$emit('input', value)
      }
    }
  }
}
</script>
