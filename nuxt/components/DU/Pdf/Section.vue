<script>
export default {
  props: {
    content: {
      default: '',
      type: String
    },
    depth: {
      default: 0,
      type: Number
    },
    id: {
      default: undefined,
      type: String
    },
    label: {
      default: '',
      type: String
    }
  },
  computed: {
    document () {
      return this.content
        ? {
            body: this.$md.compile(
              this.$md.parse(this.content)
            )
          }
        : ''
    },
    heading () {
      return `h${Math.min(this.depth + 2, 6)}`
    }
  }
}
</script>

<template>
  <div class="du-pdf-section">
    <component
      :is="heading"
      :id="id"
    >
      {{ label }}
    </component>
    <NuxtContent
      v-if="document"
      :document="document"
    />
  </div>
</template>

<style>
@media print {
  .du-pdf-section {
    page-break-inside: avoid;
  }
}
</style>
