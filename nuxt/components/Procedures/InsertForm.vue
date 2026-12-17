<template>
  <VGlobalLoader v-if="!isLoaded" />
  <validation-observer v-else-if="(procedureCategory === 'principale' || (procedureCategory === 'secondaire' && proceduresParents && proceduresParents.length > 0))" :ref="`observerAddProcedure-${procedureCategory}`" v-slot="{ handleSubmit, invalid }">
    <h4 class="font-weight-medium text-h2">
      Informations sur la procédure
    </h4>
    <form @submit.prevent="handleSubmit(createProcedure)">
      <v-container class="pa-0">
        <v-row>
          <v-col cols="6">
            <v-checkbox
              v-model="startedBeforeHuwartLaw"
              label="Cette procédure a été lancée avant le 26 mai 2026"
            />
          </v-col>
        </v-row>
        <v-row>
          <v-col cols="6" class="my-0 py-0">
            <validation-provider v-slot="{ errors }" name="Type de la procédure" rules="required">
              <v-select
                v-model="typeProcedure"
                :error-messages="errors"
                filled
                placeholder="Selectionner une option"
                label="Type de procédure"
                item-text="text"
                item-value="value"
                :items="typesProcedure"
              />
            </validation-provider>
          </v-col>
          <v-col cols="6" class="my-0 py-0">
            <p class="pt-3">
              <v-icon color="primary">
                {{ icons.mdiInformationOutline }}
              </v-icon>
              <a
                href="https://docurba.crisp.help/fr/article/comment-bien-choisir-sa-procedure-pour-faire-evoluer-son-document-durbanisme-plu-xku87n/"
                target="_blank"
              >
                Comment choisir le type de procédure</a>
              <v-icon color="primary">
                {{ icons.mdiOpenInNew }}
              </v-icon>
            </p>
          </v-col>
        </v-row>
        <v-row>
          <v-col v-if="procedureCategory === 'principale'" cols="6" class="my-0 py-0">
            <validation-provider v-slot="{ errors }" name="Type de document d'urbanisme" rules="required">
              <v-select
                v-model="typeDu"
                :error-messages="errors"
                filled
                placeholder="Selectionner une option"
                label="Type de document d'urbanisme"
                item-text="text"
                item-value="value"
                :items="typesDu"
              />
            </validation-provider>
          </v-col>
        </v-row>
        <v-row>
          <template v-if="procedureCategory === 'secondaire'">
            <v-col cols="6" class="my-0 py-0">
              <validation-provider v-slot="{ errors }" name="Procédure parente" rules="required">
                <v-select
                  v-model="procedureParent"
                  :error-messages="errors"
                  filled
                  placeholder="Selectionner une option"
                  label="Procédure parente"
                  item-value="id"
                  :items="proceduresParents"
                >
                  <template #selection="{item}">
                    {{ item.label }}
                  </template>
                  <template #item="{item}">
                    {{ item.label }}
                  </template>
                </v-select>
              </validation-provider>
            </v-col>
          </template>
        </v-row>
        <v-row v-if="procedureCategory === 'secondaire' || typeProcedure === 'Révision'">
          <v-col cols="6" class="d-flex align-start my-0 py-0">
            <v-text-field v-model="numberProcedure" filled placeholder="Ex. 4" label="Numéro de procédure" />
          </v-col>
          <v-col cols="6" class="my-0 py-0">
            <p>
              <v-icon color="primary">
                {{ icons.mdiInformationOutline }}
              </v-icon>
              Le numéro est dans l’acte
              <br>
              ex : pour une modification simplifiée n°4, saisir <strong>4</strong>
            </p>
          </v-col>
        </v-row>
        <v-row>
          <v-col cols="6" class="pt-0 pb-2">
            <v-select
              v-model="topics"
              :hide-details="topicOtherCommentSelected"
              filled
              multiple
              label="Objet de la procédure"
              return-object
              :items="topicsItems"
            />
          </v-col>
        </v-row>
        <v-row>
          <v-col v-if="topicOtherCommentSelected" cols="6" class="pt-0 pb-2">
            <validation-provider v-slot="{ errors }" name="Details de la procédure" rules="required">
              <v-textarea
                v-model="topicOtherComment"
                :error-messages="errors"
                filled
                label="Description de l’objet de la procédure"
              />
            </validation-provider>
          </v-col>
        </v-row>
        <h4 class="font-weight-medium text-h2 mt-14 mb-2">
          Personnaliser le nom de la procédure
        </h4>
        <div class="caption">
          Le nom n’a pas de valeur légale. Le personnaliser vous permet de mieux retrouver vos procédures dans Docurba.
        </div>
        <v-divider class="py-3 mt-6" />
        <v-row>
          <v-col cols="6">
            <div class="mb-2 font-weight-bold">
              1. Type de procédure<span v-if="numberProcedure">, numéro</span>, type de document<span v-if="typeDu !== 'SCOT'">, collectivité</span>
            </div>
            <p class="pt-3 indigo--text text-caption">
              <v-icon color="primary">
                {{ icons.mdiInformationOutline }}
              </v-icon>
              Généré automatiquement à partir des éléments renseignés ci-dessus.
            </p>
          </v-col>
          <v-col cols="6">
            <template v-if="typeDu === 'SCOT'">
              {{ baseName }}
            </template>
            <template v-else>
              {{ baseNameWithZoneName }}
            </template>
          </v-col>
        </v-row>
        <template v-if="typeDu === 'SCOT'">
          <v-divider class="py-3 mt-6" />
          <v-row>
            <v-col cols="6">
              <div class="mb-2 font-weight-bold">
                2. Indiquez la zone
              </div>
              <p class="pt-3 indigo--text text-caption">
                <v-icon color="primary">
                  {{ icons.mdiInformationOutline }}
                </v-icon>
                Par défaut, nous proposons celui de la collectivité porteuse.<br>
                Exemple de personnalisation : «&nbsp;BUCOPA&nbsp;» à la place de «&nbsp;SM Bugey côtière plaine de l'Ain&nbsp;».
              </p>
            </v-col>
            <v-col cols="6">
              <v-radio-group v-model="zoneName">
                <v-radio
                  :label="collectivite.intitule"
                  :value="collectivite.intitule"
                />
                <v-radio
                  label="Nom de zone personnalisé"
                  value="custom"
                />
                <v-text-field
                  v-if="customZoneNameSelected"
                  v-model="customZoneName"
                  label="nom de zone"
                  class="rounded-l-0 smaller-input-slot"
                  filled
                />
              </v-radio-group>
            </v-col>
          </v-row>
        </template>
        <v-divider class="py-3 mt-6" />
        <v-row>
          <v-col cols="6">
            <div class="mb-2 font-weight-bold">
              {{ typeDu === 'SCOT' ? '3' : '2' }}. Ajoutez un complément du nom
            </div>
            <p class="pt-3 indigo--text text-caption">
              <v-icon color="primary">
                {{ icons.mdiInformationOutline }}
              </v-icon>
              <span v-show="postfixSectoriel">Précisez le titre de votre document sectoriel afin de l’identifier plus facilement dans Docurba.<br></span>
              Exemple&nbsp;:&nbsp;«&nbsp;Reprise de la modification simplifiée n°1/pré-loi Huwart&nbsp;».
            </p>
          </v-col>
          <v-col cols="6">
            <div class="mb-2">
              Complément du nom (optionnel)
            </div>
            <v-text-field
              v-model="nameComplement"
              hide-details
              label="Complément du nom (optionnel)"
              class="rounded-l-0 smaller-input-slot"
              placeholder="Précisez le titre de la procédure (optionnel)"
              filled
            />
          </v-col>
        </v-row>
        <v-divider class="py-3 mt-6 mb-3" />
        <v-row>
          <v-col cols="6" class="mb-0 pb-0">
            <v-alert
              dense
              outlined
              color="purple"
              class="mb-0 text-caption"
            >
              Comment s’affichera le nom dans Docurba
            </v-alert>
          </v-col>
          <v-col cols="12" class="mt-0 pt-0">
            <v-alert
              v-if="completeName"
              dense
              text
              color="purple"
            >
              {{ completeName }}
            </v-alert>
            <v-alert
              v-if="baseNameErrors > 0"
              dense
              text
              type="error"
            >
              {{ baseNameErrors }}
            </v-alert>
          </v-col>
        </v-row>
        <DdtPerimeterCheckInput
          v-if="procedureCategory === 'principale'"
          v-model="perimetre"
          :communes="communes"
        />
        <v-row v-if="communesError.value">
          <v-col cols="12">
            <p class="mb-0">
              <template v-if="communesError.count">
                Vous ne pouvez pas créer de procédure concernant une seule commune depuis un EPCI.
                <template v-if="communesError.link">
                  Pour créer une procédure concernant uniquement {{ communesError.label }},
                  <nuxt-link :to="communesError.link">
                    cliquez ici
                  </nuxt-link>.
                </template>
              </template>
              <template v-else>
                Vous ne pouvez pas créer de procédure ne concernant aucune commune.
              </template>
            </p>
          </v-col>
        </v-row>
        <v-row>
          <v-col cols="12" class="d-flex mt-8">
            <v-btn
              type="submit"
              color="primary"
              depressed
              :loading="loadingSave"
              :disabled="invalid || communesError.value"
            >
              Créer la procédure
            </v-btn>
          </v-col>
        </v-row>
      </v-container>
    </form>
  </validation-observer>

  <v-container v-else>
    <v-row>
      <v-col cols="12" class="py-12">
        <p class="text-h6">
          Pas de procédure principale
        </p>
        Aucune procédure principale opposable n’a été trouvée pour la collectivité. Une procédure secondaire doit être attachée à une procédure principale opposable.
      </v-col>
    </v-row>
  </v-container>
</template>

<script>
import { mdiInformationOutline, mdiOpenInNew } from '@mdi/js'
import { uniqBy } from 'lodash'
import FormInput from '@/mixins/FormInput.js'
import { displayProcedureDocType, displayProcedureType, PROCEDURE_DOC_TYPE, PROCEDURE_STATUS, PROCEDURE_TYPE } from '~/plugins/procedure'

export default {
  name: 'AddProcedureForm',
  mixins: [FormInput],
  props: {
    procedureCategory: {
      type: String,
      required: true
    },
    collectivite: {
      type: Object,
      required: true
    }
  },
  data () {
    return {
      baseName: '',
      baseNameWithZoneName: '',
      completeName: '',
      zoneName: '',
      customZoneName: '',
      baseNameErrors: [],
      loaded: false,
      loadingSave: false,
      startedBeforeHuwartLaw: new Date() < new Date('2026-05-26'),
      typeProcedure: '',
      procedureParent: null,
      proceduresParents: null,
      numberProcedure: '',
      topics: [],
      topicsItems: [],
      topicOtherComment: '',
      typeDu: '',
      nameComplement: '',
      perimetre: null,
      icons: { mdiInformationOutline, mdiOpenInNew }
    }
  },
  computed: {
    communesError () {
      if (
        !this.communes.length ||
        !this.perimetre ||
        (this.communes.length === 1 && this.perimetre.length === 1) ||
        (this.communes.length > 1 && this.perimetre.length > 1)
      ) {
        return { value: false }
      }
      if (!this.perimetre.length) {
        return {
          count: 0,
          value: true
        }
      }

      const commune = this.communes.find(c => c.code === this.perimetre[0])
      const error = {
        count: 1,
        value: true
      }

      if (commune) {
        error.label = `${commune.intitule} (${commune.code})`
        error.link = {
          params: {
            ...this.$route.params,
            collectiviteId: commune.code
          }
        }
      }

      return error
    },
    typeCompetence () {
      return this.typeDu === 'SCOT' ? 'competenceSCOT' : 'competencePLU'
    },
    typesDu () {
      const multipleCommunesDUTypes = [
        PROCEDURE_DOC_TYPE.PLUI,
        PROCEDURE_DOC_TYPE.PLUIH,
        PROCEDURE_DOC_TYPE.PLUIM,
        PROCEDURE_DOC_TYPE.PLUIHM,
        PROCEDURE_DOC_TYPE.SCOT
      ].map(value => ({ text: displayProcedureDocType(value), value }))
      const singleCommuneDUTypes = [
        PROCEDURE_DOC_TYPE.CC,
        PROCEDURE_DOC_TYPE.PLU
      ].map(value => ({ text: displayProcedureDocType(value), value }))

      if (!this.perimetre || !this.perimetre.length) {
        return [...singleCommuneDUTypes, ...multipleCommunesDUTypes]
      }

      return this.perimetre.length === 1
        ? singleCommuneDUTypes
        : multipleCommunesDUTypes
    },
    typesProcedure () {
      if (this.procedureCategory === 'principale') {
        return [
          PROCEDURE_TYPE.DEVELOPMENT,
          PROCEDURE_TYPE.REVISION
        ].map(value => ({
          text: `${displayProcedureType(value)} (${
            this.startedBeforeHuwartLaw ? 'antérieure' : 'postérieure'
          } à la loi Huwart)`,
          value
        }))
      }

      const itemsOrValues = []

      if (this.procedureParentDocType !== PROCEDURE_DOC_TYPE.CC) {
        if (this.startedBeforeHuwartLaw) {
          itemsOrValues.push(
            PROCEDURE_TYPE.SIMPLIFIED_OR_STREAMLINED_REVISION,
            {
              text: `${displayProcedureType(PROCEDURE_TYPE.AMENDMENT)} (antérieure à la loi Huwart)`,
              value: PROCEDURE_TYPE.AMENDMENT
            },
            PROCEDURE_TYPE.SIMPLIFIED_AMENDMENT
          )
        } else {
          itemsOrValues.push({
            text: `${PROCEDURE_TYPE.AMENDMENT} (postérieure à la loi Huwart)`,
            value: PROCEDURE_TYPE.AMENDMENT
          })
        }

        itemsOrValues.push(PROCEDURE_TYPE.COMPATIBILITY)
      }

      itemsOrValues.push(PROCEDURE_TYPE.UPDATE)

      return itemsOrValues.map(item =>
        typeof item === 'string'
          ? { text: displayProcedureType(item), value: item }
          : item
      )
    },
    procedureParentObj () {
      return this.proceduresParents?.find(e => e.id === this.procedureParent)
    },
    procedureParentDocType () {
      return this.proceduresParents?.find(e => e.id === this.procedureParent)?.docType
    },
    isLoaded () {
      return this.loaded && (this.procedureCategory === 'principale' || (this.procedureCategory === 'secondaire' && this.proceduresParents !== null))
    },
    postfixSectoriel () {
      return (this.collectivite.type === 'COM' && this.perimetre.length > 1) || (this.collectivite.type !== 'COM' && this.perimetre.length < this.communes.length) ? 'S' : ''
    },
    communes () {
      const coms = this.collectivite.membres || this.collectivite.intercommunalite.membres
      const uniqComs = uniqBy(coms, 'code').filter(e => e.type === 'COM')

      if (this.collectivite.code.length < 6) {
        uniqComs.push(this.collectivite)
      }

      return uniqComs
    },
    topicOtherCommentSelected () {
      return this.topics.some(e => e.text === 'Autre')
    },
    customZoneNameSelected () {
      return this.zoneName === 'custom'
    }
  },
  watch: {
    startedBeforeHuwartLaw () {
      // Reset the selected procedure type if it is not available anymore
      if (!this.typesProcedure.some(({ value }) => value === this.typeProcedure)) {
        this.typeProcedure = ''
      }
    },
    typesDu (newTypesDu) {
      if (
        this.typeDu &&
        !newTypesDu.includes(this.typeDu)
      ) {
        this.typeDu = ''
      }
    },
    collectivite () {
      this.updateBaseName()
    },
    numberProcedure () {
      this.updateBaseName()
    },
    perimetre () {
      this.updateBaseName()
    },
    procedureCategory () {
      this.updateBaseName()
    },
    procedureParent () {
      this.updateBaseName()
    },
    procedureParentDocType () {
      this.updateBaseName()
    },
    procedureParentObj () {
      this.updateBaseName()
    },
    typeDu () {
      this.updateBaseName()
    },
    typeProcedure () {
      this.updateBaseName()
    },
    nameComplement () {
      this.updateBaseName()
    },
    zoneName () {
      this.updateBaseName()
    },
    customZoneName () {
      this.updateBaseName()
    }
  },
  async mounted () {
    try {
      if (this.procedureCategory === 'secondaire') {
        const proceduresParents = await this.getParentProcedures()
        this.proceduresParents = proceduresParents
        if (this.$route.query.secondary_id) {
          this.procedureParent = this.$route.query.secondary_id
        }
      }

      this.perimetre = this.collectivite.type === 'COM' ? [this.collectivite.code] : this.communes.map(e => e.code)
      this.loaded = true
      this.zoneName = this.collectivite.intitule
    } catch (error) {
      // eslint-disable-next-line no-console
      console.log(error)
    }
    this.topicsItems = await this.getTopicItems()
  },
  methods: {
    async getParentProcedures () {
      const procedures = await this.$procedureApi.list({
        primary: true,
        statuses: [PROCEDURE_STATUS.OPPOSABLE],
        territorialAuthorityCodes: [this.collectivite.code]
      })

      return procedures.map(procedure => ({
        ...procedure,
        label: `${
            procedure.name
          }${
            procedure.approvalDate
              ? ` - ${this.$dayjs(procedure.approvalDate).format('DD/MM/YYYY')}`
              : ''
          }`
      })).sort((a, b) => {
        return new Date(b.approvalDate) - new Date(a.approvalDate)
      })
    },
    async createProcedure () {
      this.loadingSave = true

      try {
        const responseData = await this.$procedureApi.create({
          customZoneName: this.customZoneNameSelected ? this.customZoneName : '',
          docType: this.typeDu,
          nameDetails: this.nameComplement.trim(),
          number: this.numberProcedure,
          otherTopicComment: this.topicOtherComment,
          parentId: this.procedureParent,
          startedBeforeHuwartLaw: this.startedBeforeHuwartLaw,
          territorialAuthorityCode: this.collectivite.code,
          topicNames: this.topics.map(e => e.value),
          townCodes: this.perimetre,
          type: this.typeProcedure
        })
        const procedureId = responseData.id

        this.$analytics({
          category: 'procedures',
          name: 'create_procedure',
          value: (this.completeName).trim()
        })

        this.$router.push(`/frise/${procedureId}/invite`)
      } catch (error) {
        this.error = error
        // eslint-disable-next-line no-console
        console.log(error)
      } finally {
        this.loadingSave = false
      }
    },
    async getTopicItems () {
      let { data: topics } = await this.$supabase.from('core_topic').select('name,display_name,ui_rank')
      topics = topics.sort((a, b) => {
        return a.ui_rank > b.ui_rank
      })
      // Push first item to the end.
      topics.push(topics.shift())
      return topics.map((e) => {
        return { value: e.name, text: e.display_name }
      })
    },
    async updateBaseName () {
      this.baseNameErrors = []
      const params = {
        customZoneName: this.customZoneNameSelected ? this.customZoneName : '',
        docType: this.procedureCategory === 'principale'
          ? this.typeDu
          : this.procedureParentDocType,
        nameDetails: this.nameComplement,
        number: (
          this.procedureCategory === 'secondaire' ||
          this.typeProcedure === PROCEDURE_TYPE.REVISION
        )
          ? this.numberProcedure || undefined
          : undefined,
        parentId: this.procedureParent || undefined,
        territorialAuthorityCode: this.collectivite.code,
        townCodes: (
          this.procedureParent
            ? this.procedureParentObj.towns.map(({ code }) => code)
            : this.perimetre
        ) ?? [],
        type: this.typeProcedure
      }

      if (
        params.docType &&
        params.territorialAuthorityCode &&
        params.townCodes.length &&
        params.type
      ) {
        try {
          const results = await this.$procedureApi.getName(params)
          this.baseName = results.shortName
          this.baseNameWithZoneName = results.shortNameWithZoneName
          this.completeName = results.name
        } catch {
          this.baseName = ''
          this.baseNameWithZoneName = ''
          this.completeName = ''
          this.baseNameErrors = ['Le calcul du nom a échoué']
        }
      } else {
        this.baseName = ''
        this.baseNameWithZoneName = ''
        this.completeName = ''
      }
    }
  }

}
</script>

<style lang="scss">
.smaller-input-slot .v-input__slot{
  min-height: 55px !important;
}
</style>
