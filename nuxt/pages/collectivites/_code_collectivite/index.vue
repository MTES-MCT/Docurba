<script>
import { mdiFormatListBulleted, mdiMessageAlertOutline, mdiPlus, mdiViewColumnOutline } from '@mdi/js'
import { orderBy } from 'lodash'
import { PROCEDURE_DOC_TYPE } from '~/plugins/procedure'
import { displayTerritorialAuthorityCode } from '~/plugins/territorial-authority'
import { getSortableText } from '~/plugins/utils'

export default {
  props: {
    breadcrumbRoot: {
      default: () => [],
      type: Array
    },
    intermunicipality: {
      default: null,
      type: Object
    },
    territorialAuthority: {
      default: null,
      type: Object
    }
  },
  data () {
    return {
      icons: {
        mdiMessageAlertOutline,
        mdiPlus,
        mdiFormatListBulleted,
        mdiViewColumnOutline
      },
      pageSize: 10,
      procedures: [],
      proceduresLoading: false
    }
  },
  computed: {
    departmentCode () {
      return this.territorialAuthority?.departmentCode || null
    },
    displayedCode () {
      return displayTerritorialAuthorityCode(this.territorialAuthority)
    },
    favoriteView () {
      return this.$user.profile?.poste === 'ddt' ? 'tableau' : 'liste'
    },
    intermunicipalityCode () {
      return this.territorialAuthority?.intermunicipalityCode || null
    },
    label () {
      return this.territorialAuthority?.name || ''
    },
    membersActive: {
      get () {
        return this.$route.query.perimetre === this.territorialAuthorityCode
      },
      set (newValue) {
        this.$router.push({
          query: {
            ...this.$route.query,
            perimetre: newValue ? this.territorialAuthorityCode : undefined
          }
        })
      }
    },
    menu () {
      const menu = []

      for (const [label, selection] of [
        ['PLUi', PROCEDURE_DOC_TYPE.PLUI],
        ['DU communaux', PROCEDURE_DOC_TYPE.PLU],
        ['SCoT', PROCEDURE_DOC_TYPE.SCOT]
      ]) {
        if (this.proceduresBySelection[selection]?.length) {
          menu.push({
            active: this.selection === selection,
            label,
            to: {
              query: {
                ...this.$route.query,
                details_procedures: undefined,
                page: undefined,
                procedures_secondaires: undefined,
                selection
              }
            }
          })
        }
      }

      return menu
    },
    page () {
      const pageNumber = Number(this.$route.query.page)

      return !Number.isNaN(pageNumber) && pageNumber ? pageNumber : 1
    },
    pages () {
      return this.selectedProcedures.length
        ? Math.ceil(this.selectedProcedures.length / this.pageSize)
        : 1
    },
    procedureCreationAvailable () {
      return this.$user.canCreateProcedure({
        collectivite: {
          code: this.territorialAuthorityCode,
          departementCode: this.departmentCode,
          intercommunaliteCode: this.intermunicipalityCode
        }
      })
    },
    proceduresBySelection () {
      const proceduresBySelection = {}

      this.procedures.forEach((procedure) => {
        const procedureSelection = [
          PROCEDURE_DOC_TYPE.SCOT,
          PROCEDURE_DOC_TYPE.SD
        ].includes(procedure.docType)
          ? PROCEDURE_DOC_TYPE.SCOT
          : procedure.towns.length > 1
            ? PROCEDURE_DOC_TYPE.PLUI
            : PROCEDURE_DOC_TYPE.PLU

        if (procedureSelection in proceduresBySelection) {
          proceduresBySelection[procedureSelection].push(procedure)
        } else {
          proceduresBySelection[procedureSelection] = [procedure]
        }
      })

      return proceduresBySelection
    },
    proceduresLabel () {
      switch (this.selection) {
        case PROCEDURE_DOC_TYPE.PLU:
          return 'Documents d\'urbanisme communaux'
        case PROCEDURE_DOC_TYPE.PLUI:
          return 'Plans locaux d’urbanisme intercommunaux'
        case PROCEDURE_DOC_TYPE.SCOT:
          return 'Schémas de cohérence territoriale'
        default:
          return ''
      }
    },
    proceduresPage () {
      return this.selectedProcedures
        .slice((this.page - 1) * this.pageSize, this.page * this.pageSize)
    },
    selectedProcedures () {
      if (!(this.selection in this.proceduresBySelection)) {
        return []
      }

      const selectedProcedures = this.proceduresBySelection[this.selection]

      return this.intermunicipalityCode || this.selection !== PROCEDURE_DOC_TYPE.PLU
        ? selectedProcedures
        : orderBy(
          selectedProcedures,
          ({ territorialAuthority }) =>
            territorialAuthority
              ? getSortableText(territorialAuthority.name)
              : '',
          'asc'
        )
    },
    selection () {
      return this.$route.query.selection || null
    },
    territorialAuthorityCode () {
      return this.$route.params.code_collectivite || null
    },
    view () {
      return this.$route.query.vue || null
    }
  },
  watch: {
    favoriteView: {
      handler (value) {
        if (this.view) {
          return
        }

        this.$router.replace({
          query: {
            ...this.$route.query,
            vue: value
          }
        })
      },
      immediate: true
    },
    proceduresBySelection: {
      handler (value) {
        if (
          !this.procedures.length ||
          (this.selection && value[this.selection]?.length)
        ) {
          return
        }
        for (const selection of [
          PROCEDURE_DOC_TYPE.PLUI,
          PROCEDURE_DOC_TYPE.PLU,
          PROCEDURE_DOC_TYPE.SCOT
        ]) {
          if (value[selection]?.length) {
            return this.$router.replace({
              query: {
                ...this.$route.query,
                selection
              }
            })
          }
        }
      },
      immediate: true
    },
    territorialAuthority: {
      async handler (value) {
        if (!value) {
          return
        }

        this.proceduresLoading = true
        this.procedures = await this.$procedureApi.list({
          territorialAuthorityCodes: [value.code]
        })
        this.proceduresLoading = false
      },
      immediate: true
    }
  },
  mounted () {
    this.$tally('je6JAa', {
      max: 1,
      signupDelay: 30,
      width: 650,
      hideTitle: false
    })
  },
  methods: {
    openIssueReportPopup () {
      if (!this.$user.id) {
        return
      }

      window.Tally.openPopup('3qjW27', {
        hiddenFields: {
          collectivite_id: this.$user.profile.collectivite_id,
          departement: this.$user.profile.departement,
          email: this.$user.email,
          side: this.$user.profile.side
        },
        hideTitle: true,
        width: 500
      })
    }
  }
}
</script>

<template>
  <LayoutMain
    :breadcrumb="breadcrumbRoot"
    :label="label"
    :menu="menu"
    primary
    top="94px"
  >
    <template #infos>
      <li>{{ displayedCode }}</li>
      <li v-if="territorialAuthority.members.length">
        <PageCollectivitesTowns
          v-model="membersActive"
          :label="label"
          :towns="territorialAuthority.members"
        >
          Périmètre&nbsp;: {{ territorialAuthority.members.length }} membre{{ territorialAuthority.members.length === 1 ? '' : 's' }}
        </PageCollectivitesTowns>
      </li>
      <li>
        <DULink
          :to="{
            name: 'collectivites-code_collectivite-informations',
            params: {
              code_collectivite: territorialAuthorityCode
            }
          }"
        >
          Plus d'informations
        </DULink>
      </li>
    </template>
    <template
      v-if="$user.id"
      #actions
    >
      <DUButton
        tertiary
        @actuated="openIssueReportPopup()"
      >
        <VIcon small>
          {{ icons.mdiMessageAlertOutline }}
        </VIcon>
        Signaler un problème
      </DUButton>
      <DUButton
        v-if="procedureCreationAvailable"
        primary
        :to="`/collectivites/${territorialAuthorityCode}/procedures/add`"
      >
        <VIcon small>
          {{ icons.mdiPlus }}
        </VIcon>
        Ajouter une procédure
      </DUButton>
    </template>
    <template
      v-if="proceduresPage.length"
      #default
    >
      <DUHeading>{{ proceduresLabel }}</DUHeading>
      <DUText>Date du dernier import Sudocuh&nbsp;: 16/12/2025</DUText>
      <DUGroup start>
        <DUTabs>
          <template #default="{ activeClass }">
            <NuxtLink
              :class="{ [activeClass]: view === 'liste' }"
              :to="{
                query: {
                  ...$route.query,
                  vue: 'liste'
                }
              }"
            >
              <VIcon small>
                {{ icons.mdiFormatListBulleted }}
              </VIcon>
              Liste
            </NuxtLink>
            <NuxtLink
              :class="{ [activeClass]: view === 'tableau' }"
              :to="{
                query: {
                  ...$route.query,
                  details_procedures: undefined,
                  procedures_secondaires: undefined,
                  vue: 'tableau'
                }
              }"
            >
              <VIcon small>
                {{ icons.mdiViewColumnOutline }}
              </VIcon>
              Tableau
            </NuxtLink>
          </template>
        </DUTabs>
      </DUGroup>
      <PageCollectivitesProceduresTable
        v-if="view === 'tableau'"
        :value="proceduresPage"
      />
      <template v-else>
        <PageCollectivitesProcedure
          v-for="procedure in proceduresPage"
          :key="procedure.id"
          :value="procedure"
        />
      </template>
      <DUGroup
        end
        lg
      >
        <LayoutPagination :size="pages" />
        <LayoutScrollTop />
      </DUGroup>
    </template>
    <template
      v-else-if="!proceduresLoading"
      #default
    >
      <DUHeading>Documents d'urbanisme</DUHeading>
      <DUText sm>
        Cette collectivité n'a pas de documents d'urbanisme sous sa compétence
      </DUText>
    </template>
  </LayoutMain>
</template>
