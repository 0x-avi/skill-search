import { render } from "preact"
import { App } from "./app"
import "./index.css"

const dark = matchMedia("(prefers-color-scheme: dark)")
const applyTheme = () => document.documentElement.classList.toggle("dark", dark.matches)
applyTheme()
dark.addEventListener("change", applyTheme)

render(<App />, document.getElementById("app")!)