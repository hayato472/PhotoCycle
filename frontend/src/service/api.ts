export async function checkHealth() {
  const response = await fetch('/api/health')

  if (!response.ok) {
    throw new Error('Backend connection failed')
  }

  return response.json()
}