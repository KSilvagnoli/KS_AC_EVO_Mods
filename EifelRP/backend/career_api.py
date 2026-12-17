"""
EifelRP — Phone endpoints and live hooks for the career engine and the workshop.

Kept apart from `server.py`: the companion app mixes this class in and calls `_career_tick`
once per telemetry frame.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from backend.car_sounds import FOLDER as CAR_SOUNDS, CarSounds
from backend.career import CareerEngine
from backend.cargo import CargoEngine
from backend.cargo_show import CargoShow
from backend.job_extras import JobExtras
from backend.job_filters import JobFilters
from backend.company import Company
from backend.hotkeys import play_cash_sound, play_payout_sound, play_prompt_sound, play_radar_warn_sound
from backend.money import MoneyEngine
from backend.real_weight import RealWeight
from backend.rivals import Rivals
from backend.special_jobs import SpecialJobs, SpecialJobsApi
from backend.time_trials import TimeTrials, TimeTrialsApi
from backend.visible_cargo import VisibleCargo
from backend.workshop import Workshop
from backend.ws_server import HttpRequest

if TYPE_CHECKING:
    from backend.server import EifelCompanionApp


class CareerApi(SpecialJobsApi, TimeTrialsApi):
    career: CareerEngine
    workshop: Workshop
    cargo: CargoEngine
    extras: JobExtras
    filters: JobFilters
    real_weight: RealWeight
    visible_cargo: VisibleCargo
    car_sounds: CarSounds
    cargo_show: CargoShow
    money: MoneyEngine
    company: Company

    def _career_setup(self: EifelCompanionApp) -> None:
        self.workshop = Workshop(self.db)
        self.career = CareerEngine(self.db, self.garage)
        self.workshop.names_in_game = lambda: self.career.config["build_names"]
        self.workshop.poll(0.0, force=True)
        self.career.workshop = self.workshop
        self.cargo = CargoEngine(self.db, self.garage, self.career)
        self.economy.load_fuel = self.cargo
        self.real_weight = self.cargo.real = RealWeight(self.cargo)
        self.visible_cargo = self.cargo.visible = VisibleCargo(self.cargo, self.real_weight.log)
        # Demo mode plays with a folder next to its own save, and never reaches the real mod.
        self.car_sounds = CarSounds(self.cargo, self.economy, self.db.db_path.parent / "ks_car_sounds" if self.demo_mode else CAR_SOUNDS)
        self.cargo_show = self.cargo.show = self.visible_cargo.show = CargoShow(
            self.cargo, self.real_weight.log, self.visible_cargo, self.workshop)
        self.money = MoneyEngine(self.db, self.garage, self.career)
        self.money.on_job = lambda: bool(self.contracts.active or self.messages.active_quest)
        self.economy.insurance = self.money
        self.company = Company(self.db, self.garage, self.career)
        self.extras = JobExtras(self.cargo, self.economy)
        self.special = SpecialJobs(self.garage, self.career, self.economy, self.cargo)
        self.filters = JobFilters(self.db, self.cargo, self.extras, self.special)
        self.trials = TimeTrials(self.db, self.garage, self.career.config, self.router)
        self.rivals = Rivals(self.db, self.garage, self.career.config, self.trials)
        self.trials.rival = self.rivals.to_beat
        self._last_career_market_min = -1

    def _career_routes(self: EifelCompanionApp) -> None:
        add = self.server.add_route
        add("GET", "/api/career", self._api_get_career)
        add("POST", "/api/career/config", self._api_career_config)
        add("POST", "/api/career/course", self._api_career_course)
        add("POST", "/api/career/service", self._api_career_service)
        add("POST", "/api/cargo/move", self._api_cargo_move)
        add("GET", "/api/cargo/objects", self._api_cargo_objects)
        add("POST", "/api/cargo/object", self._api_cargo_object)
        add("POST", "/api/market/inspect", self._api_market_inspect)
        add("POST", "/api/market/offer", self._api_market_offer)
        add("POST", "/api/market/buy", self._api_market_buy)
        add("POST", "/api/jobs/filter", self._api_job_filter)
        add("POST", "/api/money/bill", self._api_money_bill)
        add("POST", "/api/loan/quote", self._api_loan_quote)
        add("POST", "/api/loan/sign", self._api_loan_sign)
        add("POST", "/api/loan/late", self._api_loan_late)
        add("POST", "/api/loan/payoff", self._api_loan_payoff)
        add("POST", "/api/company/found", self._api_company_found)
        add("POST", "/api/company/send", self._api_company_send)
        add("POST", "/api/company/back", self._api_company_back)
        add("POST", "/api/workshop/pay", self._api_workshop_pay)
        add("POST", "/api/workshop/order", self._api_workshop_order)
        add("POST", "/api/workshop/name", self._api_workshop_name)
        add("POST", "/api/workshop/build", self._api_workshop_build)
        add("POST", "/api/workshop/build/delete", self._api_workshop_build_delete)
        self._special_routes()
        self._trials_routes()

    # --- Shared ---
    def _career_snapshot(self: EifelCompanionApp) -> dict[str, Any]:
        owned = {str(c["catalog_id"]) for c in self.garage.owned}
        return {
            **self.career.get_snapshot(),
            "money": self.money.get_snapshot(),
            "company": self.company.get_snapshot(),
            "cargo_alert": self.visible_cargo.alert(),
            "car_sounds": self.car_sounds.available,
            "trials": self.trials.get_snapshot(),
            "workshop": self.workshop.get_snapshot(
                owned, self.career.config["parts_billing"], self.career.at_garage
            ),
        }

    async def _career_broadcast(self: EifelCompanionApp, event: dict[str, Any] | None = None, *, money: bool = False) -> dict[str, Any]:
        """Send the new state to every open phone; `money` also refreshes bank and garage."""
        snap = self._career_snapshot()
        if money:
            await self.server.broadcast_json({"type": "economy_updated", "economy": self.db.get_economy_snapshot()})
            await self.server.broadcast_json(
                {"type": "garage_updated", "garage": self.garage.get_snapshot(include_catalog=False)}
            )
        msg: dict[str, Any] = {"type": "career_updated", "career": snap}
        if event:
            msg["event"] = event
            print(f"[Career] {event['title']} — {event['message']}", flush=True)
        await self.server.broadcast_json(msg)
        return snap

    async def _career_announce(self: EifelCompanionApp, event: dict[str, Any], *, money: bool = False) -> None:
        """Something that happened while driving: sound, pocket banner and phone notification."""
        if event["variant"] == "blitzer":
            play_radar_warn_sound(enabled=self.enable_beep)
        else:
            play_prompt_sound(enabled=self.enable_beep)
        if callable(self.on_phone_peek):
            self.on_phone_peek(event["title"], event["message"], event["icon"], False, event["variant"])
        await self._career_broadcast(event, money=money)

    # --- Live hooks ---
    async def _career_tick(self: EifelCompanionApp, frame: dict[str, Any], now: float) -> None:
        workshop_changed = self.workshop.poll(now)
        await self._special_tick(frame)
        await self._trials_tick(frame, now)
        events, changed = self.career.update(frame, self._cached_pois, now)
        for event in events:
            await self._career_announce(event)
            self.money.hold(now)
        bill = self.money.update(frame, self.career.step_km, now)
        if bill:
            await self._career_announce(bill, money=True)
        news = self.company.update(frame, self.career.step_km, self.money.quiet(now))
        if news:
            await self._career_announce(news, money=True)
            self.money.hold(now)
        minutes = int(self.career.market["left_sec"] // 60)
        if minutes != self._last_career_market_min:
            self._last_career_market_min = minutes
            changed = True
        if (changed or workshop_changed) and not events and not bill and not news:
            await self._career_broadcast()
        cargo_changed = self.cargo.update(frame)
        self.car_sounds.update(frame, now)
        weight_changed = self.real_weight.update(frame, now)
        objects_changed, warning = self.visible_cargo.update(frame, now)
        show_changed = self.cargo_show.update(frame, now)
        if warning:
            await self._career_announce(warning)
        elif objects_changed:
            await self._career_broadcast()
        if weight_changed or objects_changed or cargo_changed or show_changed:
            await self._cargo_broadcast()
        if self.real_weight.due(now):
            asyncio.create_task(asyncio.to_thread(self.real_weight.send))
        if self.cargo_show.send_due(now):
            asyncio.create_task(asyncio.to_thread(self.cargo_show.send, now))
        if self.cargo_show.pick_due():
            asyncio.create_task(asyncio.to_thread(self.cargo_show.pick))

    async def _cargo_broadcast(self: EifelCompanionApp) -> None:
        await self.server.broadcast_json(
            {
                "type": "contracts_updated",
                "contracts": self.contracts.get_snapshot(),
                "contract_live": self.contracts.latest_live,
            }
        )

    async def _career_ticket(self: EifelCompanionApp, ticket: dict[str, Any]) -> None:
        self.money.note_ticket(int(ticket.get("points") or 0))
        event = self.career.note_ticket(int(ticket.get("points") or 0))
        if event:
            await self._career_announce(event)
        else:
            await self._career_broadcast()

    # --- Endpoints ---
    async def _api_get_career(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        self.workshop.poll(0.0, force=True)
        return 200, {"career": self._career_snapshot()}

    async def _api_career_config(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        was_billing, had_loans = self.career.config["parts_billing"], self.career.config["loans"]
        self.career.set_config(req.json())
        if self.cargo.update(self.latest_telemetry):
            await self._cargo_broadcast()
        if self.career.config["parts_billing"] and not was_billing:
            self.workshop.accept_fitted()
        event = self.money.loans_off_note() if had_loans and not self.career.config["loans"] else None
        if not self.company.on:
            event = self.company.close_day(self.latest_telemetry) or event
        return 200, {"career": await self._career_broadcast(event, money=True)}

    async def _api_cargo_move(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        """Another place in the car for the active load: {"zone", "pieces"}. No zone: our own plan again."""
        body = req.json()
        self.cargo.move(str(body.get("zone") or ""), int(body.get("pieces") or 0))
        await self._cargo_broadcast()
        return 200, {"contracts": self.contracts.get_snapshot()}

    async def _api_job_filter(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        """What the player looks for: {"section": courier, rides or taxi, "set": {row: [choices]}, "sort"}."""
        body = req.json()
        section = str(body.get("section") or "")
        # New courier jobs are free at any time, so they are looked for right away. Rides and NurbTaxi wait for theirs.
        if self.filters.choose(section, body) and section == "courier":
            await asyncio.to_thread(self.contracts.generate_offers, list(self._cached_pois), dict(self.latest_telemetry))
        await self._cargo_broadcast()
        return 200, {"contracts": self.contracts.get_snapshot()}

    async def _api_cargo_objects(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        return 200, {"objects": self.cargo_show.objects()}

    async def _api_cargo_object(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        """What the player says about the object in the game: {"what", "at"}."""
        body = req.json()
        self.cargo_show.tell(str(body.get("what") or ""), body.get("at"))
        await self._cargo_broadcast()
        return 200, {"contracts": self.contracts.get_snapshot()}

    async def _api_career_course(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        event = self.career.take_course(self.latest_telemetry)
        play_cash_sound(enabled=self.enable_beep)
        return 200, {"career": await self._career_broadcast(event, money=True)}

    async def _api_career_service(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        event = self.career.service(int(body["car_id"]), [str(j) for j in body.get("jobs") or []], self.latest_telemetry)
        play_cash_sound(enabled=self.enable_beep)
        return 200, {"career": await self._career_broadcast(event, money=True)}

    async def _api_market_inspect(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        self.career.inspect(str(req.json().get("listing_id")), self.latest_telemetry)
        play_cash_sound(enabled=self.enable_beep)
        return 200, {"career": await self._career_broadcast(money=True)}

    async def _api_market_offer(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        outcome = self.career.offer(str(body.get("listing_id")), float(body.get("amount") or 0.0))
        return 200, {"outcome": outcome, "career": await self._career_broadcast()}

    async def _api_market_buy(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        car, event = self.career.buy_used(str(req.json().get("listing_id")), self.latest_telemetry)
        self.workshop.accept_fitted(car["catalog_id"])
        play_payout_sound(enabled=self.enable_beep)
        snap = await self._career_broadcast(event, money=True)
        await self._sync_and_broadcast_messages(always_broadcast=True)
        return 200, {"career": snap}

    async def _money_paid(self: EifelCompanionApp, event: dict[str, Any]) -> tuple[int, Any]:
        play_cash_sound(enabled=self.enable_beep)
        return 200, {"career": await self._career_broadcast(event, money=True)}

    async def _api_money_bill(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        return await self._money_paid(self.money.pay_bill(self.latest_telemetry))

    async def _api_loan_late(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        return await self._money_paid(self.money.pay_late(self.latest_telemetry))

    async def _api_loan_payoff(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        return await self._money_paid(self.money.pay_off(self.latest_telemetry))

    async def _api_company_found(self: EifelCompanionApp, _req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        return await self._money_paid(self.company.found(self.latest_telemetry))

    async def _api_company_send(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        event = self.company.send(str(body.get("driver")), int(body.get("car_id") or 0))
        return 200, {"career": await self._career_broadcast(event)}

    async def _api_company_back(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        event = self.company.call_back(str(req.json().get("driver")), self.latest_telemetry)
        return 200, {"career": await self._career_broadcast(event, money=True)}

    async def _api_loan_quote(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        return 200, self.money.quote(str(req.json().get("catalog_id")))

    async def _api_loan_sign(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        car, event = self.money.sign(
            str(body.get("catalog_id")), float(body.get("down") or 0.0), int(body.get("count") or 0), self.latest_telemetry
        )
        self.workshop.accept_fitted(car["catalog_id"])
        play_payout_sound(enabled=self.enable_beep)
        snap = await self._career_broadcast(event, money=True)
        await self._sync_and_broadcast_messages(always_broadcast=True)
        return 200, {"career": snap}

    async def _api_workshop_pay(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        guid = str(req.json().get("guid"))
        car = self.workshop.get_car(guid)
        bill = self.workshop.bill(car)
        if bill <= 0.0:
            raise ValueError("Nothing to pay on this car.")
        fitted = ", ".join(p["label"] for p in self.workshop.unpaid(car))
        self.career.charge(bill, "parts", f"Parts · {car['model']}", fitted, self.latest_telemetry)
        self.workshop.mark_paid(guid)
        play_cash_sound(enabled=self.enable_beep)
        event = {"title": "Parts Paid", "message": f"{car['model']}: {fitted} (€{bill:,.0f})", "icon": "🔧", "variant": "default"}
        return 200, {"career": await self._career_broadcast(event, money=True)}

    async def _api_workshop_order(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        guid, garage = str(body.get("guid")), self.career.at_garage
        if garage is None:
            raise ValueError("Park at a garage on the map to buy parts.")
        car = self.workshop.get_car(guid)
        if car["catalog_id"] not in {str(c["catalog_id"]) for c in self.garage.owned}:
            raise ValueError("You don't own that car.")
        part = self.workshop.quote(guid, str(body.get("key")), garage)
        if part["price"] > 0.0:
            self.career.charge(part["price"], "parts", f"Parts · {car['model']}", f"{part['label']} · {garage}", self.latest_telemetry)
        self.workshop.order(guid, part["key"])
        play_cash_sound(enabled=self.enable_beep)
        event = {
            "title": "Part Ordered" if part["price"] > 0.0 else "Part Ready",
            "message": f"{part['label']} for your {car['model']}. Fit it in ACE's paint shop.",
            "icon": "🔧",
            "variant": "default",
        }
        return 200, {"career": await self._career_broadcast(event, money=True)}

    async def _api_workshop_name(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        self.workshop.rename_car(str(body.get("guid")), str(body.get("name") or ""))
        return 200, {"career": await self._career_broadcast()}

    async def _api_workshop_build(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        body = req.json()
        self.workshop.poll(0.0, force=True)
        self.workshop.save_build(str(body.get("guid")), str(body.get("name") or ""))
        return 200, {"career": await self._career_broadcast()}

    async def _api_workshop_build_delete(self: EifelCompanionApp, req: HttpRequest, _params: dict[str, str]) -> tuple[int, Any]:
        self.workshop.delete_build(str(req.json().get("build_id")))
        return 200, {"career": await self._career_broadcast()}
