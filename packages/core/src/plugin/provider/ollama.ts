import { Model } from "@opencode/schema/model"
import { Provider } from "@opencode/schema/provider"
import { engines, type LocalProfile } from "@opencode/util/local-profiles"
import { Effect, Schema } from "effect"
import { createLocalProviderPlugin } from "./local.js"

const Details = Schema.Struct({
  parent_model: Schema.String.pipe(Schema.optional),
  format: Schema.String,
  family: Schema.String,
  families: Schema.Array(Schema.String).pipe(Schema.optional),
  parameter_size: Schema.String,
  quantization_level: Schema.String,
})

const RemoteModel = Schema.Struct({
  name: Schema.String,
  model: Schema.String,
  remote_model: Schema.String.pipe(Schema.optional),
  remote_host: Schema.String.pipe(Schema.optional),
  modified_at: Schema.String,
  size: Schema.Int,
  digest: Schema.String,
  details: Details,
})

const TagsResponse = Schema.Struct({ models: Schema.Array(RemoteModel) })
const ShowRequest = Schema.Struct({ model: Schema.String })
const ShowResponse = Schema.Struct({
  remote_model: Schema.optional(Schema.String),
  remote_host: Schema.optional(Schema.String),
  parameters: Schema.String.pipe(Schema.optional),
  license: Schema.String.pipe(Schema.optional),
  modified_at: Schema.String.pipe(Schema.optional),
  details: Details.pipe(Schema.optional),
  template: Schema.String.pipe(Schema.optional),
  capabilities: Schema.Array(Schema.String).pipe(Schema.optional),
  model_info: Schema.Record(Schema.String, Schema.Unknown).pipe(Schema.optional),
})

type DiscoveredModel = typeof RemoteModel.Type & { show: typeof ShowResponse.Type }
type ShowCache = {
  apiKey?: string
  entries: Map<string, { digest: string; info: typeof ShowResponse.Type }>
}

const shows = new Map<string, ShowCache>()

function contextLimit(profile: LocalProfile, item: DiscoveredModel) {
  let limit: number | undefined
  for (const [key, value] of Object.entries(item.show.model_info ?? {})) {
    if (key.endsWith(".context_length") && typeof value === "number" && Number.isSafeInteger(value) && value > 0) {
      limit = value
      break
    }
  }
  // /api/show lists one parameter per line. Only a complete, positive integer
  // can lower the architecture limit (or the catalog default if unknown).
  for (const line of item.show.parameters?.split(/[\r\n]/) ?? []) {
    const match = /^\s*num_ctx\s+(\d+)\s*$/.exec(line)
    if (!match) continue
    const cap = Number(match[1])
    if (!Number.isSafeInteger(cap) || cap <= 0) continue
    limit ??= Model.Info.default(Provider.ID.make(profile.id), Model.ID.make(item.model)).limit.context
    limit = Math.min(limit, cap)
  }
  return limit
}

const factory = (profile: LocalProfile) =>
  createLocalProviderPlugin({
    id: "opencode.provider." + profile.id,
    providerID: profile.id,
    name: profile.name,
    refreshMs: 5000,
    origin: profile.origin,
    stripPathSuffix: /\/(?:v1|api)$/,
    discover: (client) =>
      Effect.gen(function* () {
        const cached = shows.get(client.root)
        const previous = cached && cached.apiKey === client.apiKey ? cached.entries : new Map()
        shows.set(client.root, { apiKey: client.apiKey, entries: previous })
        const response = yield* client.getJson("/api/tags", TagsResponse)
        const summaries = response.models
          .filter(
            (model) =>
              model.model.length > 0 &&
              !model.remote_model &&
              !model.remote_host &&
              !/(?:^|[:/-])cloud(?:$|[-:])/i.test(model.model),
          )
          .toSorted((a, b) => a.model.localeCompare(b.model))
        const entries = new Map<string, { digest: string; info: typeof ShowResponse.Type }>()
        const models = yield* Effect.forEach(
          summaries,
          (model) =>
            Effect.gen(function* () {
              const saved = previous.get(model.model)
              const info =
                saved?.digest === model.digest
                  ? saved.info
                  : yield* client.postJson("/api/show", ShowRequest, { model: model.model }, ShowResponse)
              entries.set(model.model, { digest: model.digest, info })
              return { ...model, show: info }
            }).pipe(Effect.orElseSucceed(() => undefined)),
          { concurrency: 4 },
        )
        shows.set(client.root, { apiKey: client.apiKey, entries })
        return models.filter(
          (model): model is DiscoveredModel =>
            model !== undefined &&
            !model.show.remote_model &&
            !model.show.remote_host &&
            (model.show.capabilities?.includes("completion") ?? false),
        )
      }),
    model: (item) => ({
      id: item.model,
      name: item.name || item.model,
      family: item.show.details?.family || item.details.family,
      tools: item.show.capabilities?.includes("tools"),
      vision: item.show.capabilities?.includes("vision"),
      context: contextLimit(profile, item),
    }),
  })

export const make = factory(engines[0]!)
export const OllamaPlugin = make()
export const extraEngines = engines.slice(1).map((e) => factory(e)())
