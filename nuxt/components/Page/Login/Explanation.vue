<template>
  <VContainer>
    <VRow>
      <VCol cols="12">
        <div class="text-h1">
          Inscription réussie ! 🎉 Activation en cours
        </div>
      </VCol>
      <VCol cols="12">
        <div class="text-h2">
          Temps d'activation
        </div>
      </VCol>
    </VRow>
    <VRow>
      <VCol cols="12">
        <slot />
        <VAlert type="info">
          En cas de problème technique ou de question, n'hésitez pas à contacter l'équipe de Docurba par email&nbsp;:
          <DUActionable to="mailto:contact@docurba.beta.gouv.fr">
            contact@docurba.beta.gouv.fr
          </DUActionable>
        </VAlert>
      </VCol>
    </VRow>
    <VRow class="mb-12">
      <VCol
        class="d-flex justify-center"
        cols="12"
      >
        <VBtn
          color="primary"
          depressed
          tile
          :to="{ name: 'index' }"
          x-large
        >
          Retourner au site
        </VBtn>
      </VCol>
    </VRow>
  </VContainer>
</template>
