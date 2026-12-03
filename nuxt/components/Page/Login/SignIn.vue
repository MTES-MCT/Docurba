<script>
import { mdiArrowLeft } from '@mdi/js'
import FormInput from '@/mixins/FormInput.js'

export default {
  mixins: [FormInput],
  props: {
    label: {
      default: 'Connexion',
      type: String
    },
    toSignUp: {
      default: undefined,
      type: [String, Object]
    }
  },
  data () {
    return {
      email: '',
      error: null,
      icons: {
        mdiArrowLeft
      },
      loading: false,
      message: null,
      mustUpdatePassword: false,
      password: '',
      passwordRecovery: false
    }
  },
  computed: {
    messageVisible: {
      get () {
        return !!this.message
      },
      set () {
        this.message = null
      }
    }
  },
  methods: {
    async sendPasswordReset () {
      this.loading = true

      try {
        await this.$nuxtApi.post('/api/auth/password', {
          email: this.email,
          redirectTo: window.location.origin
        })
        this.message = `Un email de changement de mot de passe à été envoyé à ${this.email}`
      } catch (error) {
        this.message = 'Une erreur est survenue.'
      }

      this.loading = false
      this.passwordRecovery = false
    },
    async signIn () {
      this.error = null
      this.loading = true
      this.mustUpdatePassword = false

      try {
        const { error } = await this.$auth.signIn({
          email: this.email,
          password: this.password
        })

        if (error) {
          throw error
        }
      } catch (error) {
        const data = await this.$djangoApi.get('/api-internes/users/user_must_update_password', {
          email: encodeURIComponent(this.email)
        })
        this.mustUpdatePassword = !!data?.must_update_password

        if (this.mustUpdatePassword) {
          await this.sendPasswordReset()
        }

        this.error = 'Email ou mot de passe incorrect.'
      }

      this.loading = false
    },
    submit () {
      return this.passwordRecovery
        ? this.sendPasswordReset()
        : this.signIn()
    }
  }
}
</script>

<template>
  <VContainer class="fill-height">
    <VRow>
      <VCol cols="12">
        <VAlert
          v-if="error"
          type="error"
        >
          <template v-if="mustUpdatePassword">
            Les mots de passe ont été réinitialisés suite à un incident par mesure de sécurité.
            <br>
            Un lien de modification de mot de passe vient de vous être envoyé par email.
            <br>
            Pour plus d'informations, vous pouvez consulter
            <a class="white--text" href="https://docurba.crisp.help/fr/article/incident-de-securite-30flk9/" target="_blank">cet article</a>.
          </template>
          <template v-else>
            {{ error }}
          </template>
        </VAlert>
        <div class="mb-2">
          <NuxtLink :to="{ name: 'login' }">
            <VIcon
              class="mr-2"
              color="primary"
              small
            >
              {{ icons.mdiArrowLeft }}
            </VIcon>
            Retour
          </NuxtLink>
        </div>
        <VCard
          class="border-light"
          flat
        >
          <VCardTitle>
            <div class="text-h1">
              {{ passwordRecovery ? 'Récupération de mot de passe' : label }}
            </div>
          </VCardTitle>
          <ValidationObserver v-slot="{ handleSubmit }">
            <form @submit.prevent="handleSubmit(submit)">
              <VCardText>
                <VRow justify="end">
                  <VCol cols="12">
                    <ValidationProvider
                      v-slot="{ errors }"
                      name="Email"
                      rules="required|email"
                    >
                      <VTextField
                        v-model="email"
                        :error-messages="errors"
                        filled
                        label="Email"
                      />
                    </ValidationProvider>
                  </VCol>
                </VRow>
                <VRow
                  v-if="!passwordRecovery"
                  justify="end"
                >
                  <VCol cols="12">
                    <InputsPasswordTextField v-model="password" />
                  </VCol>
                  <VSpacer />
                  <VCol
                    class="pt-0"
                    cols="auto"
                  >
                    <a
                      class="primary--text"
                      href="#"
                      @click="passwordRecovery = true"
                    >
                      Mot de passe oublié ? Cliquez ici
                    </a>
                  </VCol>
                </VRow>
              </VCardText>
              <VCardActions>
                <VSpacer />
                <VBtn
                  v-if="passwordRecovery"
                  color="primary"
                  outlined
                  tile
                  @click="passwordRecovery = false"
                >
                  Retour
                </VBtn>
                <VBtn
                  v-else-if="toSignUp"
                  class="no-text-transform"
                  color="primary"
                  outlined
                  tile
                  :to="toSignUp"
                >
                  Pas de compte ? Créez en un
                </VBtn>
                <VBtn
                  color="primary"
                  depressed
                  :loading="loading"
                  tile
                  type="submit"
                >
                  {{ passwordRecovery ? 'Envoyer' : 'Se Connecter' }}
                </VBtn>
              </VCardActions>
            </form>
          </ValidationObserver>
        </VCard>
        <VSnackbar
          v-model="messageVisible"
          app
          :timeout="4000"
        >
          {{ message }}
        </VSnackbar>
      </VCol>
    </VRow>
  </VContainer>
</template>
