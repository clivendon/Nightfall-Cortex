import { useDialog } from "../ui/dialog"
import { DialogSelect } from "../ui/dialog-select"
import { DialogPrompt } from "../ui/dialog-prompt"
import { useLocation } from "../context/location"
import { useTuiPaths } from "../context/runtime"
import { useToast } from "../ui/toast"
import type { Worker } from "../swarm"
import type { Job } from "../swarm-job"
import { loadPair } from "../swarm-files"

export function useCodingJob(start: (job: Job, workers: Worker[]) => void) {
  const dialog = useDialog(),
    location = useLocation(),
    paths = useTuiPaths(),
    toast = useToast()
  return (workers: Worker[]) => {
    const online = workers.some((w) => w.kind === "cloud")
    const values = [location.current?.directory || paths.cwd, "", "", ""]
    const titles = ["Local project folder", "Implementation file", "Existing test file", "What should the code do?"]
    const prompts = [
      "Absolute folder path",
      "src/example.ts",
      "test/example.test.ts",
      "Describe the bug and expected result",
    ]
    function ask(i: number) {
      dialog.replace(() => (
        <DialogPrompt
          title={titles[i]}
          value={values[i]}
          placeholder={prompts[i]}
          description={() => (
            <text>{i === 0 ? "Linux · Bun or Python unittest · two self-contained files" : values[0]}</text>
          )}
          onConfirm={(input) => {
            const value = input.trim()
            if (!value || value.length > 6000) {
              toast.show({ variant: "warning", message: "Enter 1–6,000 characters" })
              return
            }
            values[i] = value
            if (i < 3) {
              ask(i + 1)
              return
            }
            try {
              const [root, src, test, task] = values
              const before = loadPair(root, src, test)
              const team = workers.map((w) => w.model).join(" + ")
              dialog.replace(() => (
                <DialogSelect
                  title={online ? "Share BOTH files and task with OpenCode Zen?" : "Run locally in isolation?"}
                  options={[
                    { title: "Edit selection", description: root, value: 0, onSelect: () => ask(0) },
                    { title: src, description: "Implementation", value: 1, onSelect: () => ask(1) },
                    { title: test, description: "Test file", value: 2, onSelect: () => ask(2) },
                    { title: "Edit task", description: task.slice(0, 65), value: 3, onSelect: () => ask(3) },
                    {
                      title: online
                        ? "Send files to cloud and run isolated tests"
                        : "Generate edits and run isolated tests",
                      description: team,
                      value: 4,
                      onSelect: () => start({ root, before, task }, workers),
                    },
                  ]}
                />
              ))
            } catch (e) {
              toast.show({
                variant: "warning",
                message: e instanceof Error ? e.message : "Cannot read the selected files",
              })
              ask(0)
            }
          }}
        />
      ))
    }
    ask(0)
  }
}
