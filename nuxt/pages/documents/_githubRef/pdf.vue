<script>
import slugify from 'slugify'
import orderSections from '~/mixins/orderSections'

export default {
  mixins: [orderSections],
  layout: 'print',
  data () {
    return {
      docType: '',
      flatSections: [],
      loading: true,
      name: '',
      sections: [],
      territorialAuthorityName: ''
    }
  },
  head () {
    return {
      titleTemplate: this.isProject
        ? `${this.docType} - ${this.name}`
        : this.title
    }
  },
  computed: {
    gitRef () {
      return this.$route.params.githubRef
    },
    isProject () {
      return this.gitRef.startsWith('projet')
    },
    title () {
      if (this.isProject) {
        return this.name
      }
      if (this.gitRef.startsWith('dept')) {
        return 'Trame départementale'
      }
      if (this.gitRef.startsWith('region')) {
        return 'Trame régionale'
      }
      if (this.gitRef === 'main') {
        return 'Trame nationale'
      }

      return ''
    }
  },
  watch: {
    gitRef: {
      async handler (value) {
        if (!value) {
          return
        }

        this.loading = true

        let project = null

        // Get project
        if (value.startsWith('projet')) {
          project = await this.$nuxtApi.get(`/api/projects/${value.replace('projet-', '')}`)

          if (!project) {
            this.loading = false

            return
          }

          this.docType = project.doc_type
          this.name = project.name
          this.territorialAuthorityName = (
            await this.$collectiviteApi.getFromCode(project.collectivite_id)
          ).intitule
        }

        // Get sections
        const sections = this.toSections(
          await this.$nuxtApi.get(`/api/trames/tree/${value}`),
          project
            ? ({ path }) => project.PAC.includes(path)
            : () => true
        )
        // order sections
        this.orderSections(sections, (
          await this.$supabase.from('pac_sections')
            .select('*')
            .in('ref', this.$options.filters.allHeadRefs(value, project))
        ).data)
        // Get sections contents
        this.sections = this.toContent(sections, Object.fromEntries(
          await Promise.all(
            this.toPaths(sections).map(async (path) => {
              try {
                return [path, (await this.$nuxtApi.get('/api/trames/file', {
                  path: `${path}${path.endsWith('.md') ? '' : '/intro.md'}`,
                  ref: value
                })).replace(/---([\s\S]*)---/, '')]
              } catch {
                return [path, '']
              }
            })
          )
        ))
        this.flatSections = this.toFlatSections(this.sections)

        this.loading = false

        // Wait for content to render
        await this.$nextTick()
        // Wait for children to render
        await this.$nextTick()
        // Wait for children content to render
        await this.$nextTick()
        // Wait for images to load
        await Promise.all(Array.from(this.$el.querySelectorAll('img')).map(img =>
          new Promise((resolve) => {
            if (img.complete) {
              resolve()
            } else {
              const errorListener = () => {
                img.removeEventListener('load', loadListener)
                resolve()
              }
              const loadListener = () => {
                img.removeEventListener('error', errorListener)
                resolve()
              }
              img.addEventListener('error', errorListener, { once: true })
              img.addEventListener('load', loadListener, { once: true })
            }
          })
        ))
        window.print()
        // Delay close after print
        setTimeout(() => {
          window.close()
        }, 0)
      },
      immediate: true
    }
  },
  methods: {
    toContent (sections, contentByPath) {
      return sections.map(section => ({
        ...section,
        children: section.children
          ? this.toContent(section.children, contentByPath)
          : [],
        content: contentByPath[section.path] || ''
      }))
    },
    toFlatSections (sections, depth = 0) {
      return sections.flatMap(section => [
        {
          content: section.content,
          id: section.id,
          label: section.label,
          path: section.path
        },
        ...this.toFlatSections(section.children, depth + 1)
      ])
    },
    toPaths (sections) {
      return sections.flatMap(section => [
        section.path,
        ...this.toPaths(section.children || [])
      ])
    },
    toSections (rawSections, filter) {
      const sections = []

      rawSections.forEach((rawSection) => {
        if (!filter(rawSection)) {
          return
        }

        sections.push({
          children: rawSection.children
            ? this.toSections(rawSection.children, filter)
            : [],
          id: slugify(rawSection.path.replace(/\.md$/, '').replace(/\//g, '_')),
          label: rawSection.name,
          path: rawSection.path
        })
      })

      return sections
    }
  }
}
</script>

<template>
  <VGlobalLoader v-if="loading" />
  <DUPdf v-else>
    <template #header>
      <img
        alt="République française"
        src="~/assets/images/republique-francaise-short.svg"
      >
      <p v-if="isProject">
        Direction départementale des territoires
        <br>
        {{ territorialAuthorityName }}
      </p>
    </template>
    <template #title>
      {{ title }}
    </template>
    <template #default>
      <h2>Sommaire</h2>
      <DUPdfTree :value="sections" />
      <DUPdfSection
        v-for="section in flatSections"
        :id="section.id"
        :key="section.path"
        :content="section.content"
        :depth="section.depth"
        :label="section.label"
      />
    </template>
  </DUPdf>
</template>
