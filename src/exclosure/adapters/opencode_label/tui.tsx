/** Show, below OpenCode's prompt, that the session is protected (AGT-12). */
import { Plugin } from "@opencode/plugin/tui"

export default Plugin.define({
  id: "exclosure.label",
  setup(context) {
    context.ui.slot({
      prepend: "prompt.footer",
      render: () => <text fg="#3fb950">PROTECTED by Exclosure</text>,
    })
  },
})
