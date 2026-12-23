import { useEffect, useState } from 'react'
import { checkHealth } from './service/api'

function App() {
  const [status, setStatus] = useState('Connecting...')

  useEffect(() => {
    checkHealth()
      .then((data) => {
        setStatus(
          data.status === 'ok'
            ? 'Backend connected'
            : 'Unexpected response'
        )
      })
      .catch(() => {
        setStatus('Backend connection failed')
      })
  }, [])

  return (
    <main className="min-h-screen flex flex-col items-center justify-center bg-slate-950 text-white">
      <h1 className="text-5xl font-bold">
        PhotoCycle
      </h1>

      <p className="mt-4 text-slate-400">
        Find your perfect photography moment.
      </p>

      <p className="mt-8">
        {status}
      </p>
    </main>
  )
}

export default App