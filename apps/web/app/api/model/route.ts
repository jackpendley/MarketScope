import {
  estimateModelVersions,
  forwardTest,
  modelRunRecords,
  ratingVersion,
} from "@marketscope/db";
import { scorecard } from "@/lib/model-view";
import { apiError, handleUnexpected, ok } from "@/lib/server/api";
import { getDb } from "@/lib/server/db";

export const maxDuration = 30; // the limit in app/layout.tsx covers pages only

/**
 * GET /api/model[?version=ratings-v1]
 *
 * The live forward-test scorecard (each game's last pre-kickoff estimate vs the result and the
 * nflverse close) and the committed evaluation records, for the shown version or any version with
 * stored estimates (ADR-077: ratings-v1's pre-registered forward test continues beside ratings-v1.1).
 */
export async function GET(req: Request) {
  try {
    const db = getDb();
    const requested = new URL(req.url).searchParams.get("version");
    const [shown, versions] = await Promise.all([ratingVersion(db), estimateModelVersions(db)]);
    if (requested && !versions.includes(requested))
      return apiError(
        400,
        "INVALID_PARAMETERS",
        `Unknown model version; known: ${versions.join(", ")}.`,
      );
    const version = requested ?? shown;
    if (!version) return apiError(404, "NOT_FOUND", "No model output has been written yet.");
    const [ft, runs] = await Promise.all([forwardTest(db, version), modelRunRecords(db, version)]);
    return ok(
      { scorecard: scorecard(ft.scored), pending: ft.pending, games: ft.scored, runs },
      {
        modelVersion: version,
        versions,
        firstPredictedAt: ft.firstPredictedAt,
        disclaimer: "Model estimates made before kickoff. Not betting advice.",
      },
    );
  } catch (err) {
    return handleUnexpected(err, "GET /api/model");
  }
}
