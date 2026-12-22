import { afterAll, beforeEach, expect, it } from "vitest";
import { nflGames, nflTeams, nflWeatherForecasts } from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import { gameWeather } from "./weather";

const { db, sql, close } = openTestDb();
afterAll(() => close());

const GAME = "2026_16_KC_BUF";
beforeEach(async () => {
  await resetDatabase(sql);
  await db.insert(nflTeams).values(
    ["KC", "BUF"].map((abbr) => ({
      abbr,
      franchise: abbr,
      fullName: abbr,
      nickname: abbr,
      conference: "AFC",
      division: "AFC East",
    })),
  );
  await db.insert(nflGames).values({
    gameId: GAME,
    season: 2026,
    gameType: "REG",
    week: 16,
    kickoffUtc: "2026-12-27T18:00:00Z",
    homeTeam: "BUF",
    awayTeam: "KC",
    roof: "outdoors",
    neutralSite: false,
    divisionGame: false,
  });
});

it("returns the newest forecast, the one with the shortest lead", async () => {
  const forecast = {
    gameId: GAME,
    forecastHourUtc: "2026-12-27T18:00:00Z",
    temperatureF: 24,
    windMph: 18,
    gustMph: 31,
    precipIn: 0.1,
    source: "open-meteo",
  };
  await db.insert(nflWeatherForecasts).values([
    { ...forecast, leadDays: 5, windMph: 8 },
    { ...forecast, leadDays: 2 },
  ]);
  expect(await gameWeather(db, GAME)).toMatchObject({
    roof: "outdoors",
    forecast: { leadDays: 2, windMph: 18, gustMph: 31, temperatureF: 24, precipIn: 0.1 },
  });
});

it("says when there is no forecast, and nothing for an unknown game", async () => {
  expect(await gameWeather(db, GAME)).toEqual({ roof: "outdoors", forecast: null });
  expect(await gameWeather(db, "nope")).toBeNull();
});
