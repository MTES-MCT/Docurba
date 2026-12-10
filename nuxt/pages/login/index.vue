<template>
  <v-container class="fill-height">
    <v-row class="align-self-start">
      <v-col cols="12">
        <div class="mt-2">
          <nuxt-link :to="{name: 'index'}">
            <v-icon small color="primary" class="my-2">
              {{ icons.mdiArrowLeft }}
            </v-icon>
            Retour
          </nuxt-link>
        </div>

        <div class="text-h1">
          Inscription et connexion
        </div>

        <p class="mt-4 text-body-1 g600--text">
          Les données publiques de Docurba sont accessibles librement, sans compte, en naviguant
          sur le site ou en consultant nos
          <nuxt-link :to="{name: 'dev-api'}" class="text-decoration-underline">
            API.
          </nuxt-link>
        </p>
        <p class="text-body-1 g600--text">
          La création de compte Docurba est réservée aux acteurs de la planification pour
          contribuer notamment au suivi de leurs documents d'urbanisme en cours d'élaboration.
        </p>
      </v-col>
    </v-row>
    <v-row class="d-flex align-self-start">
      <v-col cols="12">
        <div class="text-h2 mb-2">
          Vous représentez...
        </div>
      </v-col>
      <div class="du-page-login__options">
        <v-card flat class="border-light fill-height d-flex flex-column">
          <v-card-title>Les territoires</v-card-title>
          <v-card-text>
            <p>
              Vous êtes un élu, un technicien ou employé d'une collectivité, bureau d'étude ou agence d'urbanisme. Accédez simplement aux informations relatives à l'élaboration ou l'évolution de vos documents d'urbanisme
            </p>
            <div>
              Après vérification de votre accès, vous pourrez naviguer dans votre espace personnalisé.
            </div>
          </v-card-text>
          <v-card-actions class="mt-auto">
            <div class="du-page-login__btns">
              <v-btn color="primary" depressed tile :to="{name:'login-collectivites-signup'}" class="no-text-transform">
                Créer un compte territoires
              </v-btn>
              <v-btn outlined tile color="primary" :to="{name:'login-collectivites-signin'}" class="no-text-transform">
                Me connecter
              </v-btn>
            </div>
          </v-card-actions>
        </v-card>
        <div class="d-flex align-center justify-center">
          <div class="text-h2">
            Ou
          </div>
        </div>
        <v-card flat class="border-light">
          <v-card-title>Les services de l’État</v-card-title>
          <v-card-text>
            <p>
              Vous êtes un agent d'une DDT(M)/DEAL ou d'une DREAL en charge du suivi des procédures d’élaboration et d’évolution des documents d’urbanisme et/ou de la production des documents de l’État liés à ces procédures (PAC, etc.).
            </p>
            <div>
              Après vérification de votre accès, vous pourrez paramétrer votre trame de PAC départementale ou régionale, et suivre vos procédures.
            </div>
          </v-card-text>
          <v-card-actions>
            <div class="du-page-login__btns">
              <v-btn color="primary" tile depressed :to="{name:'login-ddt-signup'}" class="no-text-transform">
                Créer un compte agent de l’État
              </v-btn>
              <v-btn outlined tile color="primary" :to="{name:'login-ddt-signin'}" class="no-text-transform">
                Me connecter
              </v-btn>
            </div>
          </v-card-actions>
        </v-card>
        <div class="d-flex align-center justify-center">
          <div class="text-h2">
            Ou
          </div>
        </div>
        <v-card flat class="border-light fill-height d-flex flex-column">
          <v-card-title>La Région Île-de-France</v-card-title>
          <v-card-text>
            <p>
              Vous êtes un chargé de mission de la Région Île-de-France en charge du suivi des procédures d’élaboration et d’évolution des documents d’urbanisme
            </p>
            <div>
              Après vérification de votre accès, vous pourrez naviguer dans votre espace personnalisé.
            </div>
          </v-card-text>
          <v-card-actions class="mt-auto">
            <div class="du-page-login__btns">
              <v-btn
                class="no-text-transform"
                color="primary"
                depressed
                tile
                :to="{
                  name:'login-regions-code_region-inscription',
                  params: {
                    code_region: '11'
                  }
                }"
              >
                Créer un compte Île-de-France
              </v-btn>
              <v-btn
                class="no-text-transform"
                color="primary"
                outlined
                tile
                :to="{
                  name:'login-regions-code_region-connexion',
                  params: {
                    code_region: '11'
                  }
                }"
              >
                Me connecter
              </v-btn>
            </div>
          </v-card-actions>
        </v-card>
      </div>
    </v-row>
  </v-container>
</template>

<script>
import { mdiArrowLeft } from '@mdi/js'

export default {
  name: 'Login',
  data () {
    return {
      icons: {
        mdiArrowLeft
      }
    }
  }
}
</script>

<style>
.du-page-login__btns {
  display: flex;
  flex-wrap: wrap;
  gap: .5rem;
  justify-content: end;
  width: 100%;
}
.du-page-login__options {
  display: grid;
  gap: 24px;
  padding: 12px;
}

@media (min-width: 1264px) {
  .du-page-login__options {
    grid-auto-flow: column;
    grid-template-columns: 1fr auto 1fr auto 1fr;
  }
}
</style>
