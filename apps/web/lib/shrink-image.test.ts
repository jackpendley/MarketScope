import { expect, it } from "vitest";
import { fitWithin } from "./shrink-image";

it("shrinks only the pictures that are too large, and keeps their shape", () => {
  expect(fitWithin(1206, 2622)).toEqual({ width: 1185, height: 2576 }); // an iPhone screenshot
  expect(fitWithin(4032, 3024)).toEqual({ width: 2576, height: 1932 });
  expect(fitWithin(750, 1334)).toEqual({ width: 750, height: 1334 });
});
