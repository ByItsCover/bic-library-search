import { Router } from '@aws-lambda-powertools/event-handler/http';
import { Context, APIGatewayProxyResult, APIGatewayEvent } from 'aws-lambda';
import * as ort from "onnxruntime-node";
import logger from "./logger";
import { health } from "./healthcheck/healthcheck";
import search from "./search/search";
import { modelMiddleware, lanceMiddleware, customAuthMiddleware, hardcoverMiddleware, s3Middleware, collectGarbage } from "./middleware";


const app = new Router();

app.get('/search/health', [modelMiddleware, lanceMiddleware], health);
app.post('/search', [modelMiddleware, lanceMiddleware, customAuthMiddleware, hardcoverMiddleware, s3Middleware, collectGarbage], search);

export const handler = async (event: APIGatewayEvent, context: Context): Promise<APIGatewayProxyResult> => {
    logger.info(`Event: ${JSON.stringify(event, null, 2)}`);
    logger.info(`Context: ${JSON.stringify(context, null, 2)}`);
    ort.env.logLevel = 'verbose';
    ort.env.debug = true;
    return app.resolve(event, context);
};
