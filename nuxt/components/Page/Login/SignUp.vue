<script>
import { mdiArrowLeft } from '@mdi/js'
import FormInput from '@/mixins/FormInput.js'

export default {
  mixins: [FormInput],
  props: {
    disabled: {
      default: false,
      type: Boolean
    },
    label: {
      default: 'Inscription',
      type: String
    },
    toExplain: {
      default: undefined,
      type: [String, Object]
    },
    toSignIn: {
      default: undefined,
      type: [String, Object]
    },
    userData: {
      default: () => ({}),
      type: Object
    }
  },
  data () {
    return {
      departement: null,
      email: '',
      error: false,
      firstname: '',
      icons: {
        mdiArrowLeft
      },
      job: null,
      lastname: '',
      loading: false,
      optin: false,
      password: '',
      region: null,
      roles: null
    }
  },
  computed: {
    departmentCode () {
      return this.departement
        ? this.departement.code_departement.toString().padStart(2, '0')
        : null
    },
    jobOptions () {
      return Object.entries(this.$utils.POSTES_ETAT).map(([value, text]) => ({
        text,
        value
      }))
    },
    regionCode () {
      return this.region
        ? this.region.code.padStart(2, '0')
        : this.departement
          ? this.departement.code_region.toString().padStart(2, '0')
          : null
    },
    roleOptions () {
      return Object.entries(this.$utils.ROLES_ETAT).map(([value, text]) => ({
        text,
        value
      }))
    }
  },
  methods: {
    async signUp () {
      this.error = false
      this.loading = true

      try {
        const userData = {
          departement: this.departmentCode,
          email: this.email,
          firstname: this.firstname,
          lastname: this.lastname,
          optin: this.optin,
          other_poste: this.roles,
          password: this.password,
          poste: this.job,
          region: this.regionCode,
          ...this.userData
        }

        if (this.userData.region) {
          await this.$nuxtApi.post('/api/auth/signup/region', userData)
        } else {
          await this.$nuxtApi.post('/api/auth/signupStateAgent', { userData })
        }

        await this.$auth.signIn({
          email: this.email,
          password: this.password
        })

        if (this.toExplain) {
          this.$router.push(this.toExplain)
        }
      } catch (error) {
        this.error = true
        this.$vuetify.goTo(0)
      }

      this.loading = false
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
          Une erreur s'est produite. Vérifiez que cette adresse email n'est pas déjà associée à un compte ou essayez de nouveau dans quelques minutes.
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
              {{ label }}
            </div>
          </VCardTitle>
          <VCardText v-if="disabled">
            <VAlert
              dense
              text
              type="info"
            >
              Les créations de compte sont temporairement indisponibles. En nous excusant pour la gêne occasionnée, merci de bien vouloir nous écrire à
              <DUActionable to="mailto:contact@docurba.beta.gouv.fr?subject=Inscription">
                contact@docurba.beta.gouv.fr
              </DUActionable>
              : nous pourrons ainsi vous informer lors du rétablissement du service.
            </VAlert>
          </VCardText>
          <ValidationObserver
            v-else
            v-slot="{ handleSubmit }"
          >
            <form @submit.prevent="handleSubmit(signUp)">
              <VCardText>
                <VRow justify="start">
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
                        label="Email professionnel"
                      />
                    </ValidationProvider>
                  </VCol>
                  <VCol cols="12">
                    <InputsPasswordTextField
                      v-model="password"
                      creation
                    />
                  </VCol>
                  <VCol cols="6">
                    <ValidationProvider
                      v-slot="{ errors }"
                      name="Prénom"
                      rules="required"
                    >
                      <VTextField
                        v-model="firstname"
                        :error-messages="errors"
                        filled
                        label="Prénom"
                      />
                    </ValidationProvider>
                  </VCol>
                  <VCol cols="6">
                    <ValidationProvider
                      v-slot="{ errors }"
                      name="Nom"
                      rules="required"
                    >
                      <VTextField
                        v-model="lastname"
                        :error-messages="errors"
                        filled
                        label="Nom"
                      />
                    </ValidationProvider>
                  </VCol>
                  <VCol
                    v-if="!userData.region"
                    cols="6"
                  >
                    <ValidationProvider
                      v-slot="{ errors }"
                      name="Administration"
                      rules="required"
                    >
                      <VSelect
                        v-model="job"
                        :error-messages="errors"
                        filled
                        :items="jobOptions"
                        label="Administration"
                      />
                    </ValidationProvider>
                  </VCol>
                  <template v-if="job === 'ddt'">
                    <VCol cols="6">
                      <ValidationProvider
                        v-slot="{ errors }"
                        name="Rôle(s)"
                        rules="required"
                      >
                        <VSelect
                          v-model="roles"
                          :error-messages="errors"
                          filled
                          :items="roleOptions"
                          label="Rôle(s)"
                          multiple
                        />
                      </ValidationProvider>
                    </VCol>
                    <VCol cols="12">
                      <ValidationProvider
                        v-slot="{ errors }"
                        name="Département"
                        rules="required"
                      >
                        <VDeptAutocomplete
                          v-model="departement"
                          :error-messages="errors"
                        />
                      </ValidationProvider>
                    </VCol>
                  </template>
                  <VCol
                    v-if="job === 'dreal' || userData.region"
                    :cols="userData.region === '11' ? '6' : '12'"
                  >
                    <ValidationProvider
                      v-slot="{ errors }"
                      name="Région"
                      rules="required"
                    >
                      <VRegionAutocomplete
                        :readonly="!!userData.region"
                        :error-messages="errors"
                        label="Votre région"
                        :value="userData.region || region"
                        @input="region = $event"
                      />
                    </ValidationProvider>
                  </VCol>
                  <VCol
                    v-if="userData.region === '11'"
                    cols="6"
                  >
                    <p>
                      Si vous êtes une région
                      <u>hors</u>
                      Île-de-France, veuillez nous contacter pour échanger
                      <DUActionable to="mailto:contact@docurba.beta.gouv.fr">
                        contact@docurba.beta.gouv.fr
                      </DUActionable>
                    </p>
                  </VCol>
                  <VCol
                    v-if="userData.region"
                    cols="12"
                  >
                    <ValidationProvider
                      v-slot="{ errors }"
                      name="Département"
                      rules="required"
                    >
                      <VDeptAutocomplete
                        v-model="departement"
                        :error-messages="errors"
                        label="Département par défaut lors de la connexion"
                        :region-code="userData.region"
                      />
                    </ValidationProvider>
                  </VCol>
                  <VCol
                    v-if="!userData.region"
                    cols="12"
                  >
                    <VCheckbox
                      v-model="optin"
                      color="primary"
                      hide-details
                      label="Cochez cette case afin de recevoir nos lettres d'informations mensuelles pour ne rien louper aux dernières actualités de Docurba. Promis, seul un contenu court et pertinent vous sera envoyé une fois par mois 🌎"
                    />
                  </VCol>
                </VRow>
              </VCardText>
              <VCardActions>
                <VSpacer />
                <VBtn
                  v-if="toSignIn"
                  class="no-text-transform"
                  color="primary"
                  outlined
                  tile
                  :to="toSignIn"
                >
                  J'ai déjà un compte
                </VBtn>
                <VBtn
                  color="primary"
                  depressed
                  :loading="loading"
                  tile
                  type="submit"
                >
                  Créer mon compte
                </VBtn>
              </VCardActions>
            </form>
          </ValidationObserver>
        </VCard>
      </VCol>
    </VRow>
  </VContainer>
</template>
