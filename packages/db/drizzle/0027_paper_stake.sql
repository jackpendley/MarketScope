ALTER TABLE "paper_positions" ADD COLUMN "stake" double precision DEFAULT 1 NOT NULL;--> statement-breakpoint
ALTER TABLE "paper_positions" ADD CONSTRAINT "paper_positions_stake" CHECK ("paper_positions"."stake" > 0);--> statement-breakpoint
-- The stake is a placement column: immutable once placed, like the rest (ADR-056, ADR-089).
CREATE OR REPLACE FUNCTION paper_positions_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.mode = 'live' THEN
      RAISE EXCEPTION 'live paper positions cannot be deleted (id %)', OLD.id;
    END IF;
    RETURN OLD;
  END IF;
  IF (NEW.strategy, NEW.mode, NEW.game_id, NEW.season, NEW.week, NEW.kickoff_utc, NEW.market, NEW.side,
      NEW.line, NEW.teased_line, NEW.price, NEW.bookmaker_key, NEW.quote_observed_at, NEW.placed_at, NEW.stake)
     IS DISTINCT FROM
     (OLD.strategy, OLD.mode, OLD.game_id, OLD.season, OLD.week, OLD.kickoff_utc, OLD.market, OLD.side,
      OLD.line, OLD.teased_line, OLD.price, OLD.bookmaker_key, OLD.quote_observed_at, OLD.placed_at, OLD.stake) THEN
    RAISE EXCEPTION 'paper position placement is immutable (id %); only grading columns may change', OLD.id;
  END IF;
  RETURN NEW;
END;
$$;
