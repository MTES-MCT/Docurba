<template>
  <div>
    <div
      v-if="visible"
      role="status"
      class="d-flex align-center justify-center py-3 px-4 text-body-2 warning-bg warning-text--text"
    >

      <v-icon class="mr-2" style="color: inherit" size="20">
        {{ icons.mdiAlert }}
      </v-icon>
      <p class="mb-0">
        <span class="font-weight-bold">
          Suite à un incident technique, les pièces jointes ajoutées entre le 3 décembre et le 15 décembre peuvent ne pas avoir été correctement enregistrées.
        </span>
        <br />
        Si elles ne se téléchargent pas, nous vous recommandons de supprimer les fichiers, puis de les ajouter à nouveau.
        Pour cela, modifiez l’événement en cliquant sur le petit crayon.
        Pour toute question : contact@docurba.beta.gouv.fr
      </p>
      <v-btn
        icon
        small
        class="ml-4"
        aria-label="Fermer la bannière"
        color="inherit"
        @click="dismiss"
      >
        <v-icon size="18" class="mt-1">
          {{ icons.mdiClose }}
        </v-icon>
      </v-btn>
    </div>
  </div>
</template>

<script>
import { mdiAlert, mdiClose } from '@mdi/js'
const SESSION_KEY = 'frise-banner-dismissed'

export default {
  name: 'LoginBanner',
  data () {
    return {
      dismissed: false,
      ready: false,
      icons: { mdiAlert, mdiClose }
    }
  },
  computed: {
    visible () {
      return this.ready && !this.dismissed && this.$user?.id
    }
  },
  mounted () {
    this.dismissed = sessionStorage.getItem(SESSION_KEY) === 'true'
    this.ready = true
  },
  methods: {
    dismiss () {
      this.dismissed = true
      sessionStorage.setItem(SESSION_KEY, 'true')
    }
  }
}
</script>
