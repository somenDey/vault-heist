import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import { startGaze } from './components/gaze.ts'
import { followDeviceTheme } from './components/theme.ts'
import './styles/index.css'

followDeviceTheme()
startGaze()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
