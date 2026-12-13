// A client's TypeScript, checked against the declarations the package ships by `npm run build`, never run: the
// classes and the `fetch` functions, as the docs show them.
import { ChatAnthropic } from "@langchain/anthropic";
import { ChatOpenAI } from "@langchain/openai";
import * as reflexer from "@reflexer-ai/sdk";
import * as bedrock from "@reflexer-ai/sdk/bedrock";
import { Anthropic } from "@reflexer-ai/sdk/anthropic";
import { GoogleGenAI } from "@reflexer-ai/sdk/gemini";
import { AzureOpenAI, OpenAI } from "@reflexer-ai/sdk/openai";
import * as stock from "@anthropic-ai/sdk";
import * as google from "@google/genai";
import * as openai from "openai";

const key = process.env.REFLEXER_KEY!;
const options = { sample: 0.5, headersTimeout: 10_000 };
export const clients = [
  new OpenAI({ reflexerKey: key }), new AzureOpenAI({ reflexerKey: key }), new Anthropic({ reflexerKey: key }), new GoogleGenAI({ reflexerKey: key }),
  new openai.OpenAI({ fetch: reflexer.openai.fetch(key, options) }),
  new openai.AzureOpenAI({ fetch: reflexer.azure.fetch(key, options) }),
  new stock.Anthropic({ fetch: reflexer.anthropic.fetch(key, options) }),
  new google.GoogleGenAI({ httpOptions: { fetch: reflexer.gemini.fetch(key, options) } }),
  new ChatOpenAI({ model: "frontier-x", configuration: { fetch: reflexer.openai.fetch(key, options) } }),
];
export const chat = new ChatAnthropic({ model: "frontier-y", clientOptions: { fetch: reflexer.anthropic.fetch(key, options) } });
export const skipped = chat.invoke("Hi", { headers: { "Reflexer-Skip": "true" } });
export const onBedrock = bedrock.fetch(key);
const answer = { id: "chatcmpl-made-up", object: "chat.completion", created: 1, model: "frontier-x", choices: [] };
export const dryRun = new OpenAI({ reflexerKey: key }).chat.completions.create({ model: "frontier-x", messages: [{ role: "user", content: "Hi" }], replay_response: answer } as any);
export const dryRunOfGemini = new GoogleGenAI({ reflexerKey: key }).models.generateContent({ model: "frontier-x", contents: "Hi", config: { httpOptions: { extraBody: { replay_response: answer } } } });
