<script>
export default {
  data () {
    return {
      region: null
    }
  },
  computed: {
    regionCode () {
      return this.$route.params.code_region
    }
  },
  watch: {
    regionCode: {
      async handler (value) {
        if (value) {
          this.region = await this.$regionApi.get(value)
        }
      },
      immediate: true
    }
  }
}
</script>

<template>
  <PageLoginSignIn
    v-if="region"
    :label="`Connexion Région ${region.name}`"
    :to-sign-up="{
      name: 'login-regions-code_region-inscription',
      params: {
        code_region: regionCode
      }
    }"
  />
</template>
