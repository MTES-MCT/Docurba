<script>
export default {
  data () {
    return {
      departmentCodes: [],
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
        if (!value) {
          return
        }

        const [departments, region] = await Promise.all([
          this.$departmentApi.list({ regionCode: value }),
          this.$regionApi.get(value)
        ])

        this.departmentCodes = departments.map(({ code }) => code)
        this.region = region
      },
      immediate: true
    }
  }
}
</script>

<template>
  <PageLoginSignUp
    v-if="region"
    :disabled="regionCode !== '11'"
    :label="`Inscription Région ${region.name}`"
    :to-explain="{
      name: 'login-regions-code_region-explication',
      params: {
        code_region: regionCode
      }
    }"
    :to-sign-in="{
      name: 'login-regions-code_region-connexion',
      params: {
        code_region: regionCode
      }
    }"
    :user-data="{
      departements: departmentCodes,
      region: regionCode,
    }"
  />
</template>
