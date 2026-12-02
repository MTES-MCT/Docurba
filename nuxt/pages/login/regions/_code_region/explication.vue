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
  <PageLoginExplanation v-if="region">
    <p>
      La vérification manuelle de vos informations est nécessaire avant de valider votre accès à
      Docurba et vous permettre d’agir en tant qu’agent de la Région {{ region.name }}.
    </p>
    <p>
      Cette étape prend au maximum 48h et vous serez informé automatiquement par email dès que
      votre accès sera validé. Vous pourrez alors accéder à votre tableau de bord en cliquant sur
      le bouton "tableau de bord" depuis la page d'accueil ou directement depuis l'email vous
      informant de la validation de votre accès.
    </p>
  </PageLoginExplanation>
</template>
