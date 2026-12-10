<template>
  <v-app>
    <!-- Keeping this in case we want to make annoncements. -->
    <!-- <v-dialog v-model="showTally" eager max-width="500px">
      <v-sheet color="white">
        <iframe
          data-tally-src="https://tally.so/embed/m6kNJP?alignLeft=1&transparentBackground=1&dynamicHeight=1"
          loading="lazy"
          width="100%"
          height="650"
          frameborder="0"
          marginheight="0"
          marginwidth="0"
          title="🎨 Nouveau Tableau de Bord !"
        />
      </v-sheet>
    </v-dialog> -->
    <LayoutsAppBar flat extended>
      <v-tabs v-if="$user.profile.verified" align-with-title class="header-tabs">
        <v-tab
          v-if="$user.canViewSectionCollectivites({ departement })"
          :to="{
            name: 'ddt-departement-collectivites',
            params: { departement }
          }"
        >
          Mes collectivités
        </v-tab>
        <v-tab
          v-if="$user.canViewSectionProcedures({ departement })"
          :to="{
            name: 'ddt-departement-procedures',
            params: { departement }
          }"
        >
          Mes procédures
        </v-tab>
        <v-tab
          v-if="$user.canViewSectionTramesPAC()"
          :to="{
            name: 'trames-githubRef',
            params: {githubRef: trameRef}
          }"
        >
          Trame de PAC {{ trameRef.includes('region') ? 'régionale' : 'départementale' }}
        </v-tab>
        <v-tab
          v-if="$user.canViewSectionPAC()"
          :to="{
            name: 'ddt-departement-pac',
            params: { departement }
          }"
        >
          Mes PAC
        </v-tab>
        <v-tab
          v-if="$user.canViewProcedureSurvey() && $survey.name"
          class="du-layout-tab--highlighted"
          :to="{
            name:'ddt-departement-enquete',
            params: { departement }
          }"
        >
          {{ $survey.name }}
          <v-icon small>{{ icons.mdiCircle }}</v-icon>
        </v-tab>
      </v-tabs>
    </LayoutsAppBar>
    <v-main class="beige">
      <LayoutsHolidayBanner />
      <v-container v-if="isLoading" class="fill-height">
        <v-row justify="center" align="center">
          <v-col cols="12">
            <VGlobalLoader />
          </v-col>
        </v-row>
      </v-container>
      <template v-else>
        <nuxt v-if="isVerified" />
        <v-container v-else class="fill-height">
          <v-row justify="center" align="center">
            <v-col cols="12" class="mb-4">
              <div class="text-center text-h2">
                En attente de validation
              </div>
            </v-col>
            <v-col cols="12">
              <v-img height="200" contain src="/images/errors/maintenance.svg" />
            </v-col>
          </v-row>
        </v-container>
      </template>
    </v-main>
    <LayoutsFooter />
  </v-app>
</template>

<script>
import { mdiCircle } from '@mdi/js'

export default {
  name: 'DdtLayout',
  data () {
    return {
      icons: {
        mdiCircle
      },
      isLoading: true
      // showTally: false
    }
  },
  computed: {
    departement () {
      if (this.$route.params.departement) {
        return this.$route.params.departement
      }
      if (this.$route.params.githubRef) {
        const [scope, ref] = this.$route.params.githubRef.split('-')

        if (ref && scope === 'dept') {
          return ref.padStart(2, '0')
        }
      }

      return this.$user.profile.departement
    },
    isVerified () {
      return this.$user?.profile?.verified || this.$user.profile.is_admin
    },
    trameRef () {
      if (this.$user.canViewSectionTramesPAC()) {
        const scopes = { ddt: 'dept', dreal: 'region' }
        const poste = this.$user.profile.poste
        const code = poste === 'ddt' ? this.departement : this.$user.profile.region

        return `${scopes[poste]}-${this.$options.filters.deptToRef(code)}`
      }
      return ''
    }
  },
  async mounted () {
    await this.$user.isReady
    await this.$survey.init()
    this.isLoading = false

    if (!this.$user.canViewDDTLayout()) {
      console.warn('Page réservée aux sides État ou PPA.')
      this.$nuxt.context.redirect(302, '/')
    }

    // const displayedKey = 'tally-displayed-m6kNJP'
    // const formNb = window.localStorage.getItem(displayedKey) || 0
    // if (formNb < 1) {
    //   this.showTally = true
    //   window.Tally.loadEmbeds()
    //   localStorage.setItem(displayedKey, +formNb + 1)
    // }

    if (this.$route.query.contact) {
      this.$nuxtApi.post('/api/pipedrive/contacted', {
        email: this.$route.query.contact
      })
    }
  }
}
</script>

<style>
.header-tabs {
  border-top: solid 1px var(--v-grey-base);
  border-bottom: solid 1px var(--v-grey-base);
}
.header-tabs .v-tab {
  color: var(--v-typo-base) !important;
  text-transform: none;
}
.du-layout-tab--highlighted .v-icon {
  color: #fcc63a !important;
  margin-left: .5rem;
}
</style>
