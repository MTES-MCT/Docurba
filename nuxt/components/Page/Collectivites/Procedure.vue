<script>
import { mdiArrowRight, mdiLock } from '@mdi/js'
import { displayDate } from '~/plugins/utils'

export default {
  props: {
    value: {
      default: () => ({}),
      type: Object
    }
  },
  data () {
    return {
      icons: {
        mdiArrowRight,
        mdiLock
      }
    }
  },
  computed: {
    detailsActive: {
      get () {
        return this.detailsActiveIds.includes(this.value.id)
      },
      set (newValue) {
        if (newValue === this.detailsActiveIds.includes(this.value.id)) {
          return
        }
        if (newValue) {
          this.$router.push({
            ...this.$route,
            query: {
              ...this.$route.query,
              details_procedures: [
                ...this.detailsActiveIds,
                this.value.id
              ].join(',')
            }
          })
        } else {
          const index = this.detailsActiveIds.indexOf(this.value.id)

          this.$router.push({
            ...this.$route,
            query: {
              ...this.$route.query,
              details_procedures: this.detailsActiveIds.length === 1
                ? undefined
                : [
                    ...this.detailsActiveIds.slice(0, index),
                    ...this.detailsActiveIds.slice(index + 1)
                  ].join(',')
            }
          })
        }
      }
    },
    detailsActiveIds () {
      return this.$route.query.details_procedures
        ? this.$route.query.details_procedures.split(',')
        : []
    },
    displayedApprovalDate () {
      return this.value.approvalDate
        ? displayDate(this.value.approvalDate)
        : ''
    },
    displayedLastEventDate () {
      return this.value.lastEvent
        ? displayDate(this.value.lastEvent.date)
        : ''
    },
    displayedLastImpactfulEventDate () {
      return this.value.lastImpactfulEvent
        ? displayDate(this.value.lastImpactfulEvent.date)
        : ''
    },
    displayedPrescriptionDate () {
      return this.value.prescriptionDate
        ? displayDate(this.value.prescriptionDate)
        : ''
    },
    privateCommentAvailable () {
      return !!this.value.privateComment && this.$user.canViewProcedureCommentFromSudocuh()
    },
    secondariesActive: {
      get () {
        return this.secondariesActiveIds.includes(this.value.id)
      },
      set (newValue) {
        if (newValue === this.secondariesActiveIds.includes(this.value.id)) {
          return
        }
        if (newValue) {
          this.$router.push({
            ...this.$route,
            query: {
              ...this.$route.query,
              procedures_secondaires: [
                ...this.secondariesActiveIds,
                this.value.id
              ].join(',')
            }
          })
        } else {
          const index = this.secondariesActiveIds.indexOf(this.value.id)

          this.$router.push({
            ...this.$route,
            query: {
              ...this.$route.query,
              procedures_secondaires: this.secondariesActiveIds.length === 1
                ? undefined
                : [
                    ...this.secondariesActiveIds.slice(0, index),
                    ...this.secondariesActiveIds.slice(index + 1)
                  ].join(',')
            }
          })
        }
      }
    },
    secondariesActiveIds () {
      return this.$route.query.procedures_secondaires
        ? this.$route.query.procedures_secondaires.split(',')
        : []
    },
    sudocuhCommentAvailable () {
      return !!this.value.sudocuhComment && this.$user.canViewProcedureCommentFromSudocuh()
    },
    townsActive: {
      get () {
        return this.$route.query.perimetre === this.value.id
      },
      set (newValue) {
        this.$router.push({
          query: {
            ...this.$route.query,
            perimetre: newValue ? this.value.id : undefined
          }
        })
      }
    }
  }
}
</script>

<template>
  <DUCollapsibleCard
    v-model="secondariesActive"
    :disabled="!value.procedures.length"
    :label="`Déplier ${
      value.procedures.length === 1
        ? 'la procédure secondaire'
        : `les ${value.procedures.length} procédures secondaires`
    }`"
  >
    <template #header>
      <DUGroup
        start
        xs
      >
        <ProcedureStatus
          v-if="value.status"
          :value="value.status"
        />
        <DUGroup
          start
          xxs
        >
          <DUHeading
            :level="3"
            strong
          >
            {{ value.name }}
          </DUHeading>
          <DUDottedList sm>
            <li v-if="value.prescriptionDate">
              Prescrit le {{ displayedPrescriptionDate }}
            </li>
            <li v-if="value.approvalDate">
              Approuvé le {{ displayedApprovalDate }}
            </li>
            <li v-if="value.lastImpactfulEvent">
              Dernier événement clé le {{ displayedLastImpactfulEventDate }}&nbsp;:<em>&nbsp;{{ value.lastImpactfulEvent.name }}</em>
            </li>
          </DUDottedList>
        </DUGroup>
      </DUGroup>
      <DUGroup
        v-if="value.topics.length"
        start
        xxs
      >
        <DUGroup
          horizontal
          xs
        >
          <DUHeading :level="4">
            Objet
          </DUHeading>
          <DUTag
            v-for="topic, index in value.topics"
            :key="index"
            :title="topic.comment"
          >
            {{ topic.name }}
          </DUTag>
        </DUGroup>
      </DUGroup>
      <DUGroup
        v-if="value.comment"
        xxs
      >
        <DUHeading :level="4">
          Commentaire
        </DUHeading>
        <DUText
          :rows="2"
          sm
          :value="value.comment"
        />
      </DUGroup>
      <DUGroup
        v-if="privateCommentAvailable"
        xxs
      >
        <DUGroup
          horizontal
          start
          xs
        >
          <VIcon small>
            {{ icons.mdiLock }}
          </VIcon>
          <DUHeading :level="4">
            Commentaire visible uniquement par la DDT
          </DUHeading>
        </DUGroup>
        <DUText
          :rows="2"
          sm
          :value="value.privateComment"
        />
      </DUGroup>
      <DUGroup
        v-if="sudocuhCommentAvailable"
        xxs
      >
        <DUGroup
          horizontal
          start
          xs
        >
          <VIcon small>
            {{ icons.mdiLock }}
          </VIcon>
          <DUHeading :level="4">
            Commentaire provenant de Sudocuh visible uniquement par la DDT
          </DUHeading>
        </DUGroup>
        <DUText
          :rows="2"
          sm
          :value="value.sudocuhComment"
        />
      </DUGroup>
      <DUCollapsible
        v-model="detailsActive"
        label="Détails"
      >
        <DUGroup
          md
          start
        >
          <DUText
            v-if="value.lastEvent"
            sm
          >
            Dernier événement le {{ displayedLastEventDate }}&nbsp;:<em>&nbsp;{{ value.lastEvent.name }}</em>
          </DUText>
          <PageCollectivitesTowns
            v-model="townsActive"
            :label="value.name"
            :towns="value.towns"
          >
            Périmètre de la procédure&nbsp;: {{ value.towns.length }} commune{{ value.towns.length === 1 ? '' : 's' }}
          </PageCollectivitesTowns>
          <DUText v-if="value.startedBeforeHuwartLawVisible">
            <em>Procédure antérieure à la loi Huwart</em>
          </DUText>
          <DUDottedList sm>
            <li>Identifiant de la procédure&nbsp;: {{ value.id }}</li>
            <li v-if="value.sudocuhId">
              sudocuh&nbsp;: {{ value.sudocuhId }}
            </li>
            <li v-if="value.parentId">
              parent&nbsp;: {{ value.parentId }}
            </li>
          </DUDottedList>
        </DUGroup>
      </DUCollapsible>
      <DUGroup end>
        <DULink :to="`/frise/${value.id}`">
          Aller à la feuille de route
          <VIcon small>
            {{ icons.mdiArrowRight }}
          </VIcon>
        </DULink>
      </DUGroup>
    </template>
    <template
      v-if="value.procedures.length"
      #default
    >
      <PageCollectivitesSecondaryProcedure
        v-for="procedure in value.procedures"
        :key="procedure.id"
        :value="procedure"
      />
    </template>
  </DUCollapsibleCard>
</template>
