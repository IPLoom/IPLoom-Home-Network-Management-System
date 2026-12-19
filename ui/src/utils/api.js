import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 60000, // Increased for long-running scans
  headers: {
    'Content-Type': 'application/json'
  }
})

// Add Auth Interceptor
api.interceptors.request.use(config => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
}, error => {
  return Promise.reject(error)
})

// Handle expired/invalid tokens globally
api.interceptors.response.use(
  response => response,
  error => {
    if (error.response?.status === 401 && window.location.pathname !== '/login') {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

export default api
