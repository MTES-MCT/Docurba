<template>
  <v-container>
    <v-row>
      <v-col cols="12" class="d-flex align-center justify-space-between pb-0 pt-4">
        <h1>Mes Procédures</h1>
        <div>
          <v-btn v-if="$user.canCreateProcedure({ departement: $route.params.departement })" depressed color="primary" :to="`/ddt/${$route.params.departement}/procedures/choix-collectivite`">
            Nouvelle procédure
          </v-btn>
        </div>
      </v-col>
      <v-col v-if="!procedures" cols="12">
        <v-skeleton-loader
          type="table"
        />
      </v-col>
      <v-col v-else cols="12">
        <v-data-table
          :headers="headers"
          :items="procedures"
          :items-per-page="10"
          class="elevation-1 pa-8 procedures-dt"
          :custom-filter="customFilter"
          :search="search"
          :loading="!procedures"
          loading-text="Chargement des collectivités..."
        >
          <template #top>
            <v-row>
              <v-col v-if="$user.canViewMultipleDepartements()" cols="8" class="p-0" order="first">
                <VDeptAutocomplete
                  :default-departement-code="$route.params.departement"
                  :departements-filter="$user.profile.departements"
                  :hide-details="true"
                  :dense="true"
                  :with-label="false"
                  @input="navigateToDepartement"
                />
              </v-col>
              <v-col cols="8" class="p-0 mb-6 d-flex justify-space-between" :order="$user.canViewMultipleDepartements() ? 'last' : 'first'">
                <v-select
                  v-model="selectedTypesFilter"
                  flat
                  background-color="alt-beige"
                  hide-details
                  solo
                  dense
                  multiple
                  :items="typeFilterItems"
                >
                  <template #selection="{item, index}">
                    <div v-if="selectedTypesFilter.length === typeFilterItems.length && index === 0">
                      Tout type de procédures
                    </div>
                    <span v-else-if="selectedTypesFilter.length !== typeFilterItems.length">{{ item.text }}</span>
                  </template>
                </v-select>

                <v-select
                  v-model="selectedDocumentsFilter"
                  class="ml-2"
                  flat
                  multiple
                  background-color="alt-beige"
                  hide-details
                  solo
                  dense
                  :items="documentFilterItems"
                >
                  <template #selection="{item, index}">
                    <div v-if="documentFilterItems.length === selectedDocumentsFilter.length && index === 0">
                      Tout type de document
                    </div>
                    <span v-else-if="documentFilterItems.length !== selectedDocumentsFilter.length">
                      {{ item.text }}<span v-if="index !== selectedDocumentsFilter.length - 1">,&nbsp;</span>
                    </span>
                  </template>
                </v-select>

                <v-select
                  v-model="selectedStatusFilter"
                  class="ml-2"
                  flat
                  multiple
                  background-color="alt-beige"
                  hide-details
                  solo
                  dense
                  :items="statusFilterItems"
                >
                  <template #selection="{item, index}">
                    <div v-if="statusFilterItems.length === selectedStatusFilter.length && index === 0">
                      Tous les statuts
                    </div>
                    <span v-else-if="statusFilterItems.length !== selectedStatusFilter.length">
                      {{ item.text }}<span v-if="index !== selectedStatusFilter.length - 1">,&nbsp;</span>
                    </span>
                  </template>
                </v-select>
              </v-col>
              <v-col cols="3" offset="1" align-self="start">
                <v-text-field
                  v-model="search"
                  outlined
                  hide-details
                  dense
                  label="Rechercher une procédure..."
                />
              </v-col>
            </v-row>
          </template>

          <!-- eslint-disable-next-line -->
          <template #item.name="{ item }">
            <div class="d-flex align-center my-5">
              <nuxt-link class="font-weight-bold text-decoration-none" :to="`/frise/${item.id}`">
                {{ item.name }}
              </nuxt-link>

              <ProcedureStatus
                v-if="item.status"
                class="ml-2"
                :value="item.status"
              />
            </div>
          </template>

          <!-- eslint-disable-next-line -->
            <template #item.towns="{ item }">
            <DashboardPerimetreDialog :perimetre="item.towns" :doc-name="item.name" />
          </template>

          <!-- eslint-disable-next-line -->
          <template #item.prescriptionDate="{ item }">
            <span class="mention-grey--text">{{ item.displayedPrescriptionDate ?? '' }}</span>
          </template>

          <!-- eslint-disable-next-line -->
          <template #item.approvalDate="{ item }">
            <span class="mention-grey--text">{{ item.displayedApprovalDate ?? '' }}</span>
          </template>

          <!-- eslint-disable-next-line -->
          <template #item.lastEvent="{ item }">
            <span class="mention-grey--text">{{ item.lastEvent?.displayedDate }} - {{ item.lastEvent?.name }}</span>
          </template>
        </v-data-table>
      </v-col>
    </v-row>
  </v-container>
</template>

<script>
import dayjs from 'dayjs'
import { displayProcedureDocType, displayProcedureStatus, PROCEDURE_DOC_TYPE, PROCEDURE_STATUS } from '~/plugins/procedure'

export default {
  name: 'ProceduresDepartement',
  layout: 'ddt',
  data () {
    return {
      referentiel: null,
      typeFilterItems: [{ text: 'Procédures principales', value: 'pp' }, { text: 'Procédures secondaires', value: 'ps' }],
      documentFilterItems: [
        PROCEDURE_DOC_TYPE.CC,
        PROCEDURE_DOC_TYPE.PLU,
        PROCEDURE_DOC_TYPE.PLUI,
        PROCEDURE_DOC_TYPE.PLUIH,
        PROCEDURE_DOC_TYPE.PLUIHM,
        PROCEDURE_DOC_TYPE.PLUIM,
        PROCEDURE_DOC_TYPE.SCOT
      ].map(value => ({
        text: displayProcedureDocType(value),
        value
      })),
      statusFilterItems: [
        PROCEDURE_STATUS.ABANDONED,
        PROCEDURE_STATUS.REPEALED,
        PROCEDURE_STATUS.CANCELED,
        PROCEDURE_STATUS.APPROVED,
        PROCEDURE_STATUS.OBSOLETE,
        PROCEDURE_STATUS.IN_PROGRESS,
        PROCEDURE_STATUS.IN_PLANNING,
        PROCEDURE_STATUS.OPPOSABLE,
        PROCEDURE_STATUS.PREVIOUS
      ].map(value => ({
        text: displayProcedureStatus(value),
        value
      })),
      rawProcedures: null
    }
  },
  computed: {
    search: {
      get () {
        return this.$route.query.search || ''
      },
      set (newValue) {
        this.$utils.updateRouteQueryParam('search', newValue || undefined)
      }
    },
    documentFilterValues () {
      return this.documentFilterItems.map(({ value }) => value)
    },
    selectedDocumentsFilter: {
      get () {
        return this.$utils.getRouteQueryArray(
          this.$route.query['document-types'],
          this.documentFilterValues
        )
      },
      set (newValue) {
        this.$utils.updateRouteQueryArray(
          'document-types',
          newValue,
          this.documentFilterValues
        )
      }
    },
    statusFilterValues () {
      return this.statusFilterItems.map(({ value }) => value)
    },
    selectedStatusFilter: {
      get () {
        return this.$utils.getRouteQueryArray(
          this.$route.query.statuses,
          this.statusFilterValues
        )
      },
      set (newValue) {
        this.$utils.updateRouteQueryArray(
          'statuses',
          newValue,
          this.statusFilterValues
        )
      }
    },
    typeFilterValues () {
      return this.typeFilterItems.map(({ value }) => value)
    },
    selectedTypesFilter: {
      get () {
        return this.$utils.getRouteQueryArray(
          this.$route.query.types,
          this.typeFilterValues
        )
      },
      set (newValue) {
        this.$utils.updateRouteQueryArray(
          'types',
          newValue,
          this.typeFilterValues
        )
      }
    },
    headers () {
      return [
        { text: 'Nom', align: 'start', value: 'name', filterable: true, width: '45%' },
        { text: 'Périmètre', align: 'start', value: 'towns', filterable: false, width: '150px' },
        { text: 'Prescrit le', value: 'prescriptionDate', filterable: false, width: '135px', sort: this.sortByDate },
        { text: 'Arrêté le', value: 'approvalDate', filterable: false, width: '135px', sort: this.sortByDate },
        { text: 'Dernier évènement', value: 'lastEvent', filterable: false, sort: (a, b) => this.sortByDate(a?.date, b?.date) }
      ]
    },
    extendedSelectedDocumentsFilter () {
      return this.selectedDocumentsFilter.flatMap(docType =>
        docType.startsWith(PROCEDURE_DOC_TYPE.PLUI)
          ? [docType, `${PROCEDURE_DOC_TYPE.PLUIS}${docType.slice(4)}`]
          : [docType]
      )
    },
    procedures () {
      const proceduresAndFilters = this.rawProcedures?.filter((e) => {
        return e.creationDate &&
        this.extendedSelectedDocumentsFilter.includes(e.docType) &&
          ((this.selectedTypesFilter.includes('pp') && !e.parentId) ||
          (this.selectedTypesFilter.includes('ps') && e.parentId)) &&
          (!e.status || this.selectedStatusFilter.includes(e.status))
      })
      return proceduresAndFilters
    }
  },
  async mounted () {
    try {
      if (!this.$user.canViewSectionProcedures({ departement: this.$route.params.departement })) {
        this.$nuxt.context.redirect(302, '/')
      }
      const procedures = await this.$procedureApi.list({
        departmentCode: this.$route.params.departement
      })
      this.rawProcedures = procedures.map((procedure) => {
        const rawProcedure = { ...procedure }

        if (procedure.approvalDate) {
          rawProcedure.displayedApprovalDate = dayjs(procedure.approvalDate)
            .format('DD/MM/YYYY')
        }
        if (procedure.prescriptionDate) {
          rawProcedure.displayedPrescriptionDate = dayjs(procedure.prescriptionDate)
            .format('DD/MM/YYYY')
        }
        if (procedure.lastEvent?.date) {
          rawProcedure.lastEvent = {
            ...procedure.lastEvent,
            displayedDate: dayjs(procedure.lastEvent.date).format('DD/MM/YYYY')
          }
        }

        return rawProcedure
      })
    } catch (error) {
      // eslint-disable-next-line no-console
      console.log('ERROR: ', error)
    }
  },
  methods: {
    customFilter (value, search, item) {
      if (!search?.length) { return true }

      const normalizedValue = item.procedureName.toLocaleLowerCase().normalize('NFKD').replace(/\p{Diacritic}/gu, '')
      const normalizedSearch = search.toLocaleLowerCase().normalize('NFKD').replace(/\p{Diacritic}/gu, '')

      return normalizedValue.includes(normalizedSearch)
    },
    navigateToDepartement (departementObject) {
      if (!departementObject) {
        return
      }
      const departement = departementObject.code_departement.toString().padStart('2', '0')
      this.$router.push({
        ...this.$route,
        params: {
          ...this.$route.params,
          departement
        }
      })
    },
    sortByDate (a, b) {
      return dayjs(a || 0) - dayjs(b || 0)
    }
  }
}
</script>
<style lang="scss">
.procedures-dt {
  tr td{
    border-bottom: none !important;
  }
  tr th{
    font-size: 14px !important;
    color: #000 !important;
  }
}
</style>
