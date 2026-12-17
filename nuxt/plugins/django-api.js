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

  inject('djangoApi', {
    async get (path, params) {
      const headers = getRequestHeaders()
      const { data: responseData } = await djangoAxios.get(path, {
        headers,
        params
      })
      if (responseData.results === undefined) {
        return responseData
      }

      const results = []
      results.push(...responseData.results)
      if (responseData.num_pages > 1) {
        let nextUrl = responseData.next
        while (nextUrl !== null) {
          const { data: response } = await $axios.get(nextUrl, { headers })
          results.push(...response.results)
          nextUrl = response.next
        }
      }

      return results
    },
    async post (path, params) {
      const { data } = await djangoAxios.post(path, params, {
        headers: getRequestHeaders()
      })

      return data
    },
    async patch (path, params) {
      const { data } = await djangoAxios.patch(path, params, {
        headers: getRequestHeaders()
      })

      return data
    },
    async delete (path) {
      const { data } = await djangoAxios.delete(path, {
        headers: getRequestHeaders()
      })

      return data
    }
  })
}

export function toQueries ({ apiKey, apiParams, get, key, params }) {
  if (!params[key]) {
    return []
  }
  if (params[key].length < 100) {
    return [get({
      ...apiParams,
      [apiKey]: params[key]
    })]
  }

  const queries = []

  for (let i = 0; i < params[key].length; i += 100) {
    queries.push(get({
      ...apiParams,
      [apiKey]: params[key].slice(i, i + 100)
    }))
  }

  return queries
}
