import Qs from 'qs'

export default ({ $axios, $user }, inject) => {
  const djangoAxios = $axios.create({
    baseURL: process.env.DJANGO_API_BASE_URL,
    paramsSerializer: params => Qs.stringify(params, { arrayFormat: 'repeat', encode: false })
  })

  function getRequestHeaders () {
    return $user.supabase_access_token
      ? { 'Supabase-Authorization': $user.supabase_access_token, 'Supabase-Authorization-Refresh': $user.supabase_refresh_token }
      : undefined
  }

  async function singleOrList (data, headers) {
    if (data.results === undefined) {
      return data
    }

    const results = [...data.results]

    if (data.num_pages > 1) {
      let nextUrl = data.next

      while (nextUrl !== null) {
        const { data: nextData } = await $axios.get(nextUrl, { headers })

        results.push(...nextData.results)

        nextUrl = nextData.next
      }
    }

    return results
  }

  inject('djangoApi', {
    async get (path, params) {
      const headers = getRequestHeaders()
      const { data } = await djangoAxios.get(path, { headers, params })

      return await singleOrList(data, headers)
    },
    async post (path, params) {
      const { data } = await djangoAxios.post(path, params, {
        headers: getRequestHeaders()
      })

      return data
    },
    async patch (path, params) {
      const headers = getRequestHeaders()
      const { data } = await djangoAxios.patch(path, params, { headers })

      return await singleOrList(data, headers)
    },
    async delete (path) {
      const { data } = await djangoAxios.delete(path, {
        headers: getRequestHeaders()
      })

      return data
    }
  })
}
