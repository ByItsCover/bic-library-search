import { InferenceSession, Tensor } from "onnxruntime-node";
import { Tokenizer } from "@huggingface/tokenizers";
import { readFile } from "fs/promises";
import { ClipTokenizer } from "./clip/tokenizer";
import { constants } from "../constants";


const loadTokenizer = async (mainPath: string, configPath: string): Promise<[Tokenizer, any]> => {
    const mainPromise = readFile(mainPath, 'utf-8');
    const configPromise = readFile(configPath, 'utf-8');

    const tokenizerJson = JSON.parse(await mainPromise);
    const tokenizerConfigJson = JSON.parse(await configPromise);
    return [
        new Tokenizer(tokenizerJson, tokenizerConfigJson),
        tokenizerConfigJson
    ];
}

const embedText = async (
    text: string, clipSessionPromise: Promise<InferenceSession>, tokenizerPromise: Promise<ClipTokenizer>
) => {
    const tokenizer = await tokenizerPromise;
    const tokenIds = tokenizer.encode(text);
    const tokensTensor = new Tensor(constants.tokens_type, tokenIds, [1, tokenIds.length]);

    const clipSession = await clipSessionPromise;
    const embedRes = await clipSession.run({"text": tokensTensor});

    return Array.prototype.slice.call(embedRes["embeddings"].data);
};

export { loadTokenizer, embedText };
