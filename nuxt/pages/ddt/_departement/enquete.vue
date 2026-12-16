<script>
import { mdiInformationOutline, mdiOpenInNew } from '@mdi/js'
import { uniq } from 'lodash'
import { displayDate } from '~/plugins/utils'

export default {
  data () {
    return {
      entries: [],
      icons: {
        mdiInformationOutline,
        mdiOpenInNew
      },
      intermunicipalities: [],
      loading: true
    }
  },
  computed: {
    departmentCode () {
      return this.$route.params.departement || null
    },
    displayedEndDate () {
      return displayDate(this.$survey.endDate.toJSON())
    },
    itemsPage () {
      return this.pageSize
        ? this.searchedItems
          .slice((this.page - 1) * this.pageSize, this.page * this.pageSize)
        : this.searchedItems
    },
    filteredItems () {
      return this.validationRequiredOnly
        ? this.validationRequiredItems
        : this.intermunicipalityCode
          ? this.items.filter(({ territorialAuthority }) => [
            territorialAuthority.code,
            territorialAuthority.intermunicipalityCode
          ].includes(this.intermunicipalityCode))
          : this.items
    },
    intermunicipalityCode: {
      get () {
        return this.$route.query.epci || ''
      },
      set (value) {
        this.$router.push({
          query: {
            ...this.$route.query,
            a_valider: undefined,
            epci: value || undefined
          }
        })
      }
    },
    intermunicipalityOptions () {
      return this.intermunicipalities.map(({ code, name }) => ({
        label: name,
        value: code
      }))
    },
    items () {
      return this.entries.map(entry => ({
        id: entry.id,
        procedures: entry.territorialAuthority.procedures.map(procedure => ({
          approvalDate: displayDate(procedure.approvalDate),
          id: procedure.id,
          name: procedure.name,
          prescriptionDate: displayDate(procedure.prescriptionDate),
          status: procedure.status,
          topicDetails: procedure.topicDetails,
          topics: procedure.topics
        })),
        respondant: entry.respondant,
        responseDate: displayDate(entry.responseDate),
        search: `${entry.territorialAuthority.code}${
          entry.territorialAuthority.name.toLowerCase()
            .normalize('NFKD')
            .replace(/[^a-z0-9]/g, '')
        }`,
        territorialAuthority: {
          code: entry.territorialAuthority.code,
          name: entry.territorialAuthority.name,
          intermunicipalityCode: entry.territorialAuthority.intermunicipalityCode,
          type: entry.territorialAuthority.type
        },
        validated: entry.validated
      }))
    },
    page () {
      const pageNumber = Number(this.$route.query.page)

      return !Number.isNaN(pageNumber) && pageNumber ? pageNumber : 1
    },
    pageSize () {
      return this.intermunicipalityCode || this.validationRequiredOnly ? 0 : 10
    },
    pages () {
      return this.searchedItems.length && this.pageSize
        ? Math.ceil(this.searchedItems.length / this.pageSize)
        : 1
    },
    query: {
      get () {
        return this.$route.query.r || ''
      },
      set (value) {
        this.$router.push({
          query: {
            ...this.$route.query,
            r: value || undefined
          }
        })
      }
    },
    searchedItems () {
      if (!this.query) {
        return this.filteredItems
      }

      const normalizedQuery = this.query.toLowerCase()
        .normalize('NFKD')
        .replace(/[^a-z0-9]/g, '')

      return normalizedQuery
        ? this.filteredItems.filter(({ search }) =>
          search.includes(normalizedQuery)
        )
        : this.filteredItems
    },
    validationRequiredCount () {
      return this.validationRequiredItems.length
    },
    validationRequiredItems () {
      return this.items.filter(({ validated }) => !validated)
    },
    validationRequiredOnly: {
      get () {
        return !!this.$route.query.a_valider
      },
      set (value) {
        this.$router.push({
          query: {
            ...this.$route.query,
            a_valider: value ? 'oui' : undefined,
            epci: undefined
          }
        })
      }
    }
  },
  watch: {
    departmentCode: {
      async handler (value) {
        if (!value) {
          return
        }

        this.loading = true
        this.entries = await this.$survey.getEntries({
          departmentCode: value
        })
        this.intermunicipalities = await this.$territorialAuthorityApi.list({
          codes: uniq(this.entries.map(entry =>
            entry.territorialAuthority?.intermunicipalityCode
          ).filter(Boolean))
        })
        this.loading = false
      },
      immediate: true
    }
  },
  created () {
    if (!this.$user.canViewProcedureSurvey()) {
      return this.$nuxt.context.redirect(302, '/')
    }
  },
  methods: {
    async toggleItem (id) {
      const index = this.entries.findIndex(entry => entry.id === id)
      const updatedEntry = await this.$survey.toggleEntry(
        this.entries[index],
        !this.entries[index].validated
      )

      this.entries = [
        ...this.entries.slice(0, index),
        updatedEntry,
        ...this.entries.slice(index + 1)
      ]
    },
    async validatePage () {
      const ids = this.itemsPage.map(({ id }) => id)
      const updatedEntries = await this.$survey.toggleEntries(
        this.entries.filter(entry =>
          ids.includes(entry.id) && !entry.validated
        ),
        true
      )
      this.entries = this.entries.map(entry =>
        updatedEntries.find(({ id }) => id === entry.id) || entry
      )
    }
  }
}
</script>

<template>
  <LayoutMain highlighted>
    <DUGroup xs>
      <DUGroup
        lg
        pad-lg
      >
        <DUHeading :level="1">
          {{ $survey.name }}
        </DUHeading>
        <DUGroup
          start
          xs
        >
          <DUText>
            L’enquête annuelle sur l’état d’avancement des documents d’urbanisme est disponible sur Docurba jusqu’au {{ displayedEndDate }}
          </DUText>
          <DULink to="https://docurba.crisp.help/fr/article/1d1qw5l/">
            Consignes et astuces dans notre FAQ
            <VIcon small>
              {{ icons.mdiOpenInNew }}
            </VIcon>
          </DULink>
        </DUGroup>
      </DUGroup>
      <DUGroup
        v-if="!loading"
        card
        pad-x-md
        pad-y-xl
        xl
      >
        <DUGroup
          between
          md
        >
          <DUGroup
            v-if="validationRequiredCount"
            horizontal
            md
          >
            <DUField
              id="filter-all"
              v-model="validationRequiredOnly"
              type="checkbox"
            >
              Afficher toutes les collectivités à valider ({{ validationRequiredCount }} restante{{ validationRequiredCount === 1 ? '' : 's' }})
            </DUField>
            <DUGroup
              v-if="intermunicipalityOptions.length"
              horizontal
              xs
            >
              <VAutocomplete
                v-model="intermunicipalityCode"
                clearable
                dense
                filled
                hide-details
                :items="intermunicipalityOptions"
                item-text="label"
                item-value="value"
                placeholder="Tous les EPCIs"
              />
              <VIcon
                class="du-page-survey__info"
                title="Le filtre EPCI se base sur la géographie et non sur la compétence"
              >
                {{ icons.mdiInformationOutline }}
              </VIcon>
            </DUGroup>
          </DUGroup>
          <DUAlert
            v-else
            sm
            success
          >
            Toutes vos collectivités sont validées, félicitations !
          </DUAlert>
          <VTextField
            v-model="query"
            dense
            filled
            hide-details
            placeholder="Rechercher une collectivité"
          />
        </DUGroup>
        <DUGroup
          v-if="itemsPage.length"
          md
        >
          <DUTable
            cols="5 2 5 3 3 3 3 9"
            top="142px"
          >
            <template #header>
              <DUTableCell>
                Nom
              </DUTableCell>
              <DUTableCell>
                Type
              </DUTableCell>
              <DUTableCell>
                Procédures
              </DUTableCell>
              <DUTableCell>
                Statut
              </DUTableCell>
              <DUTableCell>
                Prescrit le
              </DUTableCell>
              <DUTableCell>
                Approuvé le
              </DUTableCell>
              <DUTableCell>
                Objet
              </DUTableCell>
              <DUTableCell>
                {{ $survey.name }}
                <VIcon
                  small
                  title="Pour chaque collectivité, contrôlez les dates de prescription et d’approbation des procédures principales. Si tout est en ordre, validez l'état de la collectivité."
                >
                  {{ icons.mdiInformationOutline }}
                </VIcon>
                <DUButton
                  v-if="validationRequiredCount"
                  sm
                  tertiary
                  @actuated="validatePage()"
                >
                  Valider toute la page
                </DUButton>
              </DUTableCell>
            </template>
            <template #default>
              <DUTableRow
                v-for="item in itemsPage"
                :key="item.id"
              >
                <DUTableCell
                  target="_blank"
                  :to="`/collectivites/${item.territorialAuthority.code}`"
                >
                  <strong>
                    {{ item.territorialAuthority.code }} {{ item.territorialAuthority.name }}
                  </strong>
                </DUTableCell>
                <DUTableCell>
                  {{ item.territorialAuthority.type }}
                </DUTableCell>
                <DUTableGroup cols="5 3 3 3 3">
                  <DUTableRow
                    v-for="procedure in item.procedures"
                    :key="procedure.id"
                    secondary
                    target="_blank"
                    :title="procedure.name"
                    :to="`/frise/${procedure.id}`"
                  >
                    <DUTableCell link>
                      <DUEllipsis tag="strong">
                        {{ procedure.name }}
                      </DUEllipsis>
                    </DUTableCell>
                    <DUTableCell>
                      <ProcedureStatus
                        v-if="procedure.status"
                        :value="procedure.status"
                      />
                    </DUTableCell>
                    <DUTableCell>
                      {{ procedure.prescriptionDate }}
                    </DUTableCell>
                    <DUTableCell>
                      {{ procedure.approvalDate }}
                    </DUTableCell>
                    <DUTableCell vertical>
                      <DUTag
                        v-for="topic in procedure.topics"
                        :key="topic"
                        sm
                        :title="topic === 'Autre' ? procedure.topicDetails : undefined"
                      >
                        {{ topic }}
                      </DUTag>
                    </DUTableCell>
                  </DUTableRow>
                </DUTableGroup>
                <DUTableCell>
                  <PageDepartementsEnqueteValidation
                    :id="`validation--${item.id}`"
                    :procedures-count="item.procedures.length"
                    :respondant="item.respondant"
                    :value="item.validated"
                    @input="toggleItem(item.id)"
                  />
                </DUTableCell>
              </DUTableRow>
            </template>
          </DUTable>
          <LayoutPagination :size="pages" />
        </DUGroup>
        <DUText v-else>
          Aucune collectivité ne correspond à ces critères
        </DUText>
      </DUGroup>
    </DUGroup>
  </LayoutMain>
</template>

<style>
.du-page-survey__info {
  color: #000091 !important;
}
</style>
