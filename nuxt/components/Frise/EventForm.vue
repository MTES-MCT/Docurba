<template>
  <v-row v-if="!loading" class="mb-8">
    <v-col cols="12">
      <v-card outlined class="pa-4">
        <validation-observer ref="observerEventForm" v-slot="{ handleSubmit }">
          <form @submit.prevent="handleSubmit(saveEvent)">
            <v-container>
              <v-col cols="12">
                <p class="text-caption mention-grey--text">
                  ⚠️ <i>Le dépôt sur Docurba ne vaut pas dépôt légal.</i><br>
                  <i>Pensez, le cas échéant, à déposer vos documents sur @ctes et le Géoportail de l’Urbanisme.</i>
                </p>
              </v-col>
              <v-row>
                <v-col cols="12">
                  <FriseEventSelector v-model="event.name" :procedure="procedure" />
                </v-col>
                <v-col cols="12">
                  <VTextDatePicker v-model="event.dateEvenement" label="Date de l'évènement" />
                </v-col>
                <v-col v-if="!validDate" cols="12">
                  <validation-provider
                    v-slot="{ errors }"
                    :custom-messages="{ required: 'Cochez cette case ou changez la date de l\'évènement' }"
                    :rules="{ required: { allowFalse: false } }"
                  >
                    <v-checkbox
                      v-model="overrideHuwartField"
                      :error-messages="errors"
                      :label="`Cet évènement de lancement est ${procedure.started_before_huwart_law ? 'postérieur' : 'antérieur'} au 26 mai 2026 mais la procédure a été définie comme lancée ${procedure.started_before_huwart_law ? 'avant' : 'après'} le 26 mai 2026 lors de sa création. Cochez cette case pour changer la définition de cette procédure.`"
                    />
                  </validation-provider>
                </v-col>
                <v-col cols="12">
                  <v-textarea
                    v-model="event.description"
                    label="Description"
                    filled
                    hide-details=""
                  />
                </v-col>
                <v-col cols="12">
                  <validation-provider v-slot="{ errors }" name="Visibilité de l'évènement" rules="required">
                    <v-select
                      v-model="event.visibility"
                      label="Visibilité de l'évènement"
                      filled
                      :error-messages="errors"
                      hide-details="auto"
                      :items="[
                        {value: 'public', text: 'Publique - Visible par le grand public'},
                        {value: 'private', text: 'Privé - Visible uniquement par les collaborateur·ices de la procédure'},
                      ]"
                    />
                  </validation-provider>
                </v-col>
                <v-col cols="12">
                  <FriseEventAttachementsCard v-model="attachements" />
                </v-col>
              </v-row>

              <v-col cols="12">
                <v-row>
                  <v-spacer />
                  <v-col cols="auto">
                    <v-btn color="primary" outlined tile :to="`/frise/${procedure.id}`">
                      Annuler
                    </v-btn>
                  </v-col>
                  <v-col v-if="eventId" cols="auto">
                    <v-dialog v-model="deleteModal" max-width="320px">
                      <template #activator="{on}">
                        <v-btn tile outlined color="error" v-on="on">
                          Supprimer
                        </v-btn>
                      </template>
                      <v-card>
                        <v-card-title>
                          Confirmer la suppression ?
                        </v-card-title>
                        <v-card-text>
                          Cette action est définitive.
                        </v-card-text>
                        <v-card-actions>
                          <v-spacer />
                          <v-btn color="primary" outlined @click="deleteModal = false">
                            Annuler
                          </v-btn>
                          <v-btn color="error" @click="archiveEvent">
                            <v-icon>{{ icons.mdiTrashCan }}</v-icon> Supprimer
                          </v-btn>
                        </v-card-actions>
                      </v-card>
                    </v-dialog>
                  </v-col>
                  <v-col cols="auto">
                    <v-btn type="submit" :loading="saving" color="primary" tile>
                      {{ eventId ? 'Modifier' : 'Créer' }}
                    </v-btn>
                  </v-col>
                </v-row>
              </v-col>
            </v-container>
          </form>
        </validation-observer>
      </v-card>
    </v-col>
  </v-row>
  <VGlobalLoader v-else />
</template>

<script>
import { pick } from 'lodash'
import { mdiTrashCan } from '@mdi/js'
import FormInput from '@/mixins/FormInput.js'
import { getLaunchEvent } from '@/plugins/event'

export default {
  mixins: [FormInput],
  props: {
    procedure: {
      type: Object,
      required: true
    },
    value: {
      type: Object,
      default () {
        return {}
      }
    },
    eventId: {
      type: String,
      default () {
        return this.$route.params.eventId
      }
    }
  },
  data () {
    const defaultEvent = {
      name: this.$route.query.eventType || '',
      dateEvenement: null,
      description: '',
      attachements: [],
      visibility: null
    }

    return {
      defaultEvent,
      event: Object.assign({}, defaultEvent, {
        description: '',
        procedureId: this.procedure.id
      }, this.value),
      eventTypeIdByName: {},
      attachements: this.value?.attachements ? this.value?.attachements : [],
      icons: { mdiTrashCan },
      loading: !!this.eventId,
      saving: false,
      deleteModal: false,
      overrideHuwartField: false
    }
  },
  computed: {
    // Check if the lauch event date is compatible with the before Huwart law procedure field
    validDate () {
      return !this.event.dateEvenement ||
        !this.launchEvent ||
        this.procedure.started_before_huwart_law === (
          new Date(this.event.dateEvenement) < new Date('2026-05-26')
        )
    },
    launchEvent () {
      return !!this.event.name && getLaunchEvent(this.event.name)
    }
  },
  watch: {
    procedure: {
      async handler (value) {
        if (!value) {
          return
        }

        const eventTypes = await this.$procedureEvent.getTypes(value.doc_type)
        const eventTypeIdByName = {}
        eventTypes.forEach(({ id, name }) => {
          eventTypeIdByName[name] = id
        })
        this.eventTypeIdByName = eventTypeIdByName
      },
      immediate: true
    }
  },
  mounted () {
    this.loading = false
  },
  methods: {
    async saveAttachements () {
      const modifiedAttachements = this.attachements.filter((attachement) => {
        return attachement.state !== 'old'
      })

      await Promise.all(modifiedAttachements.map((attachement) => {
        if (attachement.state === 'new') {
          return this.$supabase.storage.from('doc-events-attachements').upload(attachement.path, attachement.file)
        } else if (attachement.state === 'removed') {
          return this.$supabase.storage.from('doc-events-attachements').remove([attachement.path])
        } else { return null }
      }))
    },
    async saveEvent () {
      try {
        this.saving = true

        this.event.attachements = this.attachements.filter(attachement => attachement.state !== 'removed')
          .map(attachement => ({ id: attachement.id, name: attachement.name }))

        const eventTypeId = this.eventTypeIdByName[this.event.name]
        const upsertEvent = {
          ...pick(this.event, ['dateEvenement', 'visibility', 'description', 'attachements']),
          eventTypeId: eventTypeId ?? null,
          otherName: this.event.name // TODO: replace by "eventTypeId ? '' : this.event.name" after stopping using event.type elsewhere
        }

        let savedEvent = null
        if (this.eventId) {
          savedEvent = await this.$djangoApi.patch(`/api-internes/evenements/${this.eventId}/`, upsertEvent)
        } else {
          const payload = {
            ...upsertEvent,
            procedureId: this.procedure.id
          }
          savedEvent = await this.$djangoApi.post('/api-internes/evenements/', payload)
        }

        // Update this.attachements with path returned from savedEvent, keeping state
        for (const savedAttachement of savedEvent.attachements) {
          const attachement = this.attachements.find(a => a.id === savedAttachement.id)
          if (attachement) {
            attachement.path = savedAttachement.path
          }
        }
        await this.saveAttachements()

        if (this.overrideHuwartField) {
          await this.$supabase.from('procedures').update({
            started_before_huwart_law: !this.procedure.started_before_huwart_law
          }).eq('id', this.procedure.id)
        }

        this.$analytics({
          category: 'frp',
          name: this.eventId ? 'update_event' : 'create_event',
          value: this.event.name
        })

        this.$nuxtApi.post('/api/slack/notify/frp', {
          userData: this.$user.profile,
          eventData: upsertEvent,
          procedureData: this.procedure
        })

        this.saving = false
        this.$router.push(`/frise/${this.procedure.id}`)
      } catch (error) {
        console.log(error)
      }
    },
    async archiveEvent () {
      this.saveAttachements()
      await this.$djangoApi.delete(`/api-internes/evenements/${this.eventId}/`)
      this.$router.push({ name: 'frise-procedureId', params: { procedureId: this.procedure.id }, query: this.$route.query })
    }
  }
}
</script>
