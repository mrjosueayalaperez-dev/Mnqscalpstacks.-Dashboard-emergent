// ============================================================================
//  ShadowExecutionAddOn.cs — Stage 1 (shadow mode), Live-Execution Program
//
//  STATUS: CODE-COMPLETE / NOT COMPILED. There is no NinjaTrader or .NET
//  build environment on the machine where this file was written. Its first
//  compile happens on the founder's desktop during Stage 1 setup (see the
//  desktop setup sheet). It must not be described as tested until it has
//  compiled in NinjaTrader 8 and run against Sim101 under the Stage 1
//  session protocol.
//
//  WHAT IT DOES (Stage 0 design §1.4 / §2.1 hop [7], proposal §3.3):
//  Polls a local inbox folder for shadow intents handed down by the host
//  agent, submits each approved intent to the SIMULATOR account (Sim101)
//  as a market entry, and the moment the entry fills, attaches the
//  structural stop and the target as ONE broker-side OCO bracket — an
//  entry is never left naked (design §2.3). It streams acknowledgements,
//  fills, exits, rejections and alarms back to the host agent as outcome
//  files, verifies bracket attachment on every fill (an unattached
//  bracket is a critical anomaly: immediate flatten attempt + alarm,
//  design §2.5), and carries its own independent 15:40 ET hard-flatten
//  (founder's margin ruling, Dec 4, 2026).
//
//  STAGE 1 GUARD — SIMULATOR ONLY, BY CONSTRUCTION:
//  The only account name this code will ever submit to is the compile-
//  time constant "Sim101" below. There is no setting, file, or intent
//  field that can change it in this build. Every submission path
//  re-verifies the account name immediately before submitting; an
//  intent naming any other account is refused and alarmed, and an
//  execution event seen on any other account raises an alarm. This
//  build is INCAPABLE of submitting an order to a live account.
//
//  KILL PATHS IMPLEMENTED HERE (design §2.4, as far as an AddOn can):
//    1. Dashboard kill — arrives via the host as a KILL command file:
//       cancel working orders, flatten, latch halted until restart.
//    2. Physical kill — closing NinjaTrader stops everything; the
//       broker-side bracket still protects an open position.
//    7. Host watchdog time exit — arrives as a FLATTEN command file.
//    8. (The OIF emergency channel is the host's, not this AddOn's.)
//  Plus this AddOn's own 15:40 ET hard-flatten timer, independent of
//  the host agent and of the cloud.
//
//  CHANNEL LAYOUT (under <UserDataDir>\ShadowStage1\):
//    inbox\    intent-<id>.json, command-flatten-<id>.json,
//              command-kill-<id>.json        (written by the host agent)
//    outbox\   outcome-<id>.json           (written by this AddOn)
//              addon_heartbeat.txt         (touched every timer tick)
//    shadow_addon_config.json              {"instrument": "MNQ 03-27"}
//              — the front-month instrument, set by hand per the
//              Stage 1 front-month procedure (proposal §3.5).
// ============================================================================

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows.Threading;
using Newtonsoft.Json.Linq;
using NinjaTrader.Cbi;
using NinjaTrader.NinjaScript;

namespace NinjaTrader.NinjaScript.AddOns
{
    public class ShadowExecutionAddOn : AddOnBase
    {
        // The ONLY account this Stage 1 build may touch. Compile-time
        // constant — deliberately not configurable.
        private const string SimAccountName = "Sim101";

        // MNQ tick size; prices from intents are already on-tick.
        private const double TickSize = 0.25;

        private DispatcherTimer timer;
        private string rootDir;
        private string inboxDir;
        private string outboxDir;
        private string configPath;

        private bool halted;                 // kill latch (path 1)
        private bool hardFlattenDoneToday;   // 15:40 ET latch
        private DateTime hardFlattenDate = DateTime.MinValue;

        private sealed class PendingBracket
        {
            public string IntentId;
            public string SignalId;
            public string Direction;         // LONG | SHORT
            public double StopPrice;
            public double TargetPrice;
            public int Quantity;
            public Instrument Instrument;
            public DateTime EntryFilledAtUtc;
            public bool BracketSubmitted;
            public bool BracketVerified;
            public bool ExitReported;
            public double EntryFillPrice;
        }

        // Keyed by the entry order's Name ("SHADOW-<intentId>").
        private readonly Dictionary<string, PendingBracket> pending =
            new Dictionary<string, PendingBracket>();

        // Broker-event deduplication by execution id (design §2.1 hop [7]).
        private readonly HashSet<string> seenExecutionIds =
            new HashSet<string>();

        private static readonly TimeZoneInfo Eastern =
            TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "Shadow Execution (Stage 1 — Sim101 only)";
            }
            else if (State == State.Active)
            {
                rootDir = Path.Combine(Core.Globals.UserDataDir,
                                       "ShadowStage1");
                inboxDir = Path.Combine(rootDir, "inbox");
                outboxDir = Path.Combine(rootDir, "outbox");
                configPath = Path.Combine(rootDir,
                                          "shadow_addon_config.json");
                Directory.CreateDirectory(inboxDir);
                Directory.CreateDirectory(outboxDir);

                foreach (Account account in Account.All)
                {
                    account.ExecutionUpdate += OnExecutionUpdate;
                    account.OrderUpdate += OnOrderUpdate;
                }

                timer = new DispatcherTimer
                {
                    Interval = TimeSpan.FromSeconds(1)
                };
                timer.Tick += OnTimerTick;
                timer.Start();
                WriteOutcome("ACK", null, null,
                    new JObject { ["detail"] = "AddOn started; "
                        + "Stage 1 simulator-only build armed" });
            }
            else if (State == State.Terminated)
            {
                if (timer != null)
                {
                    timer.Stop();
                    timer.Tick -= OnTimerTick;
                }
                foreach (Account account in Account.All)
                {
                    account.ExecutionUpdate -= OnExecutionUpdate;
                    account.OrderUpdate -= OnOrderUpdate;
                }
            }
        }

        // ------------------------------------------------------------------
        // Account access — the guard lives here and is re-checked at
        // every submission site.
        // ------------------------------------------------------------------

        private Account SimAccount()
        {
            return Account.All.FirstOrDefault(
                a => a.Name == SimAccountName);
        }

        private bool IsSim(Account account)
        {
            return account != null && account.Name == SimAccountName;
        }

        private Instrument ConfiguredInstrument(out string error)
        {
            error = null;
            if (!File.Exists(configPath))
            {
                error = "shadow_addon_config.json is missing — the "
                    + "front-month instrument has not been set "
                    + "(Stage 1 front-month procedure)";
                return null;
            }
            try
            {
                JObject cfg = JObject.Parse(File.ReadAllText(configPath));
                string name = (string)cfg["instrument"];
                if (string.IsNullOrWhiteSpace(name))
                {
                    error = "config carries no instrument name";
                    return null;
                }
                Instrument instrument = Instrument.GetInstrument(name);
                if (instrument == null)
                {
                    error = "instrument not found: " + name;
                    return null;
                }
                if (instrument.Expiry.Date < DateTime.Today)
                {
                    error = "configured instrument is expired: " + name
                        + " — roll the front month per procedure";
                    return null;
                }
                return instrument;
            }
            catch (Exception ex)
            {
                error = "config unreadable: " + ex.Message;
                return null;
            }
        }

        // ------------------------------------------------------------------
        // Timer: heartbeat, inbox poll, independent 15:40 hard-flatten,
        // bracket verification sweep.
        // ------------------------------------------------------------------

        private void OnTimerTick(object sender, EventArgs e)
        {
            try
            {
                File.WriteAllText(
                    Path.Combine(outboxDir, "addon_heartbeat.txt"),
                    DateTime.UtcNow.ToString("o"));
                PollInbox();
                CheckHardFlatten();
                VerifyBrackets();
            }
            catch (Exception ex)
            {
                WriteOutcome("ALARM", null, null,
                    new JObject { ["detail"] = "AddOn timer error: "
                        + ex.Message });
            }
        }

        private void CheckHardFlatten()
        {
            DateTime etNow = TimeZoneInfo.ConvertTimeFromUtc(
                DateTime.UtcNow, Eastern);
            if (etNow.Date != hardFlattenDate)
            {
                hardFlattenDate = etNow.Date;
                hardFlattenDoneToday = false;
            }
            if (hardFlattenDoneToday)
                return;
            if (etNow.TimeOfDay < new TimeSpan(15, 40, 0))
                return;
            Account sim = SimAccount();
            if (sim == null)
                return;
            bool anyOpen = sim.Positions.Any(
                p => p.Quantity != 0);
            if (anyOpen)
            {
                FlattenAll(sim, "HARD_FLATTEN_1540_ADDON");
                WriteOutcome("FLATTEN", null, null, new JObject
                {
                    ["reason"] = "HARD_FLATTEN_1540_ADDON",
                    ["detail"] = "AddOn independent 15:40 ET "
                        + "hard-flatten (founder margin ruling)"
                });
            }
            hardFlattenDoneToday = true;
        }

        private void VerifyBrackets()
        {
            Account sim = SimAccount();
            if (sim == null)
                return;
            foreach (PendingBracket pb in pending.Values.ToList())
            {
                if (!pb.BracketSubmitted || pb.BracketVerified
                    || pb.ExitReported)
                    continue;
                // Give the platform a few seconds to work the orders.
                if ((DateTime.UtcNow - pb.EntryFilledAtUtc)
                        .TotalSeconds < 5)
                    continue;
                bool stopWorking = sim.Orders.Any(o =>
                    o.Name.StartsWith("SHADOW-STOP-")
                    && o.Instrument == pb.Instrument
                    && (o.OrderState == OrderState.Working
                        || o.OrderState == OrderState.Accepted));
                bool targetWorking = sim.Orders.Any(o =>
                    o.Name.StartsWith("SHADOW-TGT-")
                    && o.Instrument == pb.Instrument
                    && (o.OrderState == OrderState.Working
                        || o.OrderState == OrderState.Accepted));
                if (stopWorking && targetWorking)
                {
                    pb.BracketVerified = true;
                }
                else
                {
                    // Design §2.5: an unattached bracket is critical —
                    // flatten attempt + alarm, and the host reports it
                    // as a Stage 1 stop condition.
                    WriteOutcome("BRACKET_ANOMALY", pb.IntentId,
                        pb.SignalId, new JObject
                        {
                            ["detail"] = "protective bracket not "
                                + "verified working after entry fill; "
                                + "flattening immediately",
                            ["stop_working"] = stopWorking,
                            ["target_working"] = targetWorking
                        });
                    FlattenAll(sim, "BRACKET_ANOMALY");
                    pb.BracketVerified = true;  // do not re-fire
                }
            }
        }

        // ------------------------------------------------------------------
        // Inbox processing
        // ------------------------------------------------------------------

        private void PollInbox()
        {
            foreach (string path in Directory.GetFiles(inboxDir, "*.json")
                         .OrderBy(p => p))
            {
                string file = Path.GetFileName(path);
                try
                {
                    JObject payload = JObject.Parse(
                        File.ReadAllText(path));
                    if (file.StartsWith("intent-"))
                        HandleIntent(payload);
                    else if (file.StartsWith("command-flatten-"))
                        HandleFlattenCommand(payload);
                    else if (file.StartsWith("command-kill-"))
                        HandleKillCommand(payload);
                }
                catch (Exception ex)
                {
                    WriteOutcome("ALARM", null, null, new JObject
                    {
                        ["detail"] = "inbox file failed: " + file
                            + " — " + ex.Message
                    });
                }
                finally
                {
                    try { File.Delete(path); }
                    catch { /* a locked file is retried next tick */ }
                }
            }
        }

        private void HandleIntent(JObject intent)
        {
            string intentId = (string)intent["intent_id"];
            string signalId = (string)intent["signal_id"];

            if (halted)
            {
                WriteOutcome("REJECTION", intentId, signalId,
                    new JObject { ["detail"] = "AddOn is halted "
                        + "(kill latch); restart NinjaTrader to re-arm" });
                return;
            }
            // The Stage 1 guard, at the door: an intent naming any
            // account other than the simulator is refused + alarmed.
            if ((string)intent["target_account"] != SimAccountName)
            {
                WriteOutcome("ALARM", intentId, signalId, new JObject
                {
                    ["detail"] = "intent named a non-simulator "
                        + "account and was refused: "
                        + (string)intent["target_account"]
                });
                return;
            }
            Account sim = SimAccount();
            if (sim == null)
            {
                WriteOutcome("ALARM", intentId, signalId, new JObject
                {
                    ["detail"] = "Sim101 account not present in "
                        + "NinjaTrader — nothing submitted"
                });
                return;
            }
            if (sim.Connection == null
                || sim.Connection.Status != ConnectionStatus.Connected)
            {
                WriteOutcome("REJECTION", intentId, signalId,
                    new JObject { ["detail"] = "simulator connection "
                        + "is not Connected — nothing submitted" });
                return;
            }
            string error;
            Instrument instrument = ConfiguredInstrument(out error);
            if (instrument == null)
            {
                WriteOutcome("ALARM", intentId, signalId,
                    new JObject { ["detail"] = error });
                return;
            }
            if ((string)intent["symbol"] != "MNQ"
                || (int)intent["qty"] != 1)
            {
                WriteOutcome("REJECTION", intentId, signalId,
                    new JObject { ["detail"] = "intent is not 1 MNQ — "
                        + "refused by the AddOn's own scope check" });
                return;
            }

            string direction = (string)intent["direction"];
            var pb = new PendingBracket
            {
                IntentId = intentId,
                SignalId = signalId,
                Direction = direction,
                StopPrice = (double)intent["structural_stop"],
                TargetPrice = (double)intent["target"],
                Quantity = 1,
                Instrument = instrument,
            };
            string orderName = "SHADOW-" + intentId;
            Order entry = sim.CreateOrder(
                instrument,
                // Futures: Sell opens a short (SellShort is the
                // equities action; MNQ entries use Buy/Sell).
                direction == "LONG" ? OrderAction.Buy
                                    : OrderAction.Sell,
                OrderType.Market, OrderEntry.Automated,
                TimeInForce.Gtc, 1, 0, 0, string.Empty, orderName,
                Core.Globals.MaxDate, null);
            pending[orderName] = pb;
            // Final re-verification immediately before submission:
            // the account object used is the one named Sim101.
            if (!IsSim(sim))
            {
                pending.Remove(orderName);
                WriteOutcome("ALARM", intentId, signalId, new JObject
                {
                    ["detail"] = "account guard failed at submit "
                        + "time — nothing submitted"
                });
                return;
            }
            sim.Submit(new[] { entry });
            WriteOutcome("ACK", intentId, signalId, new JObject
            {
                ["detail"] = "entry submitted to Sim101",
                ["instrument"] = instrument.FullName
            });
        }

        private void HandleFlattenCommand(JObject cmd)
        {
            if ((string)cmd["target_account"] != SimAccountName)
            {
                WriteOutcome("ALARM", null, null, new JObject
                {
                    ["detail"] = "flatten command named a "
                        + "non-simulator account and was ignored"
                });
                return;
            }
            Account sim = SimAccount();
            if (sim == null)
                return;
            FlattenAll(sim, (string)cmd["reason"] ?? "HOST_FLATTEN");
            WriteOutcome("FLATTEN", (string)cmd["intent_id"], null,
                new JObject
                {
                    ["reason"] = (string)cmd["reason"]
                        ?? "HOST_FLATTEN"
                });
        }

        private void HandleKillCommand(JObject cmd)
        {
            halted = true;   // latched until NinjaTrader restarts
            Account sim = SimAccount();
            if (sim != null)
                FlattenAll(sim, "KILL_COMMAND");
            WriteOutcome("KILL", null, null, new JObject
            {
                ["reason"] = (string)cmd["reason"] ?? "KILL",
                ["detail"] = "kill latch set; no new intents will "
                    + "be accepted until NinjaTrader restarts"
            });
        }

        // ------------------------------------------------------------------
        // Flatten: cancel this AddOn's working orders on the instrument
        // set, then close any open simulator position at market.
        // ------------------------------------------------------------------

        private void FlattenAll(Account sim, string reason)
        {
            if (!IsSim(sim))
                return;
            foreach (Order order in sim.Orders.Where(o =>
                         o.OrderState == OrderState.Working
                         || o.OrderState == OrderState.Accepted)
                     .ToList())
            {
                sim.Cancel(new[] { order });
            }
            foreach (Position position in sim.Positions
                         .Where(p => p.Quantity != 0).ToList())
            {
                OrderAction closeAction =
                    position.MarketPosition == MarketPosition.Long
                        ? OrderAction.Sell
                        : OrderAction.BuyToCover;
                Order close = sim.CreateOrder(
                    position.Instrument, closeAction, OrderType.Market,
                    OrderEntry.Automated, TimeInForce.Gtc,
                    position.Quantity, 0, 0, string.Empty,
                    "SHADOW-FLATTEN-" + reason, Core.Globals.MaxDate,
                    null);
                sim.Submit(new[] { close });
            }
        }

        // ------------------------------------------------------------------
        // Broker events — bracket attachment, exits, deduplication.
        // ------------------------------------------------------------------

        private void OnExecutionUpdate(object sender,
                                       ExecutionEventArgs args)
        {
            if (args.Execution == null)
                return;
            // Any execution on a non-simulator account is an alarm —
            // this build submits to Sim101 only, so such an event can
            // only mean something outside this program traded.
            if (!IsSim(args.Execution.Order.Account))
            {
                WriteOutcome("ALARM", null, null, new JObject
                {
                    ["detail"] = "execution seen on a non-simulator "
                        + "account: "
                        + args.Execution.Order.Account.Name
                });
                return;
            }
            if (args.Error != ErrorCode.NoError)
                return;
            string executionId = args.Execution.Id;
            if (executionId != null && !seenExecutionIds.Add(executionId))
                return;  // duplicate broker event — already journaled

            Order order = args.Execution.Order;
            double price = args.Execution.Price;
            int qty = args.Execution.Quantity;

            // Entry fill → attach the bracket as ONE OCO pair, now.
            PendingBracket pb;
            if (order.Name != null
                && pending.TryGetValue(order.Name, out pb)
                && !pb.BracketSubmitted)
            {
                pb.EntryFillPrice = price;
                pb.EntryFilledAtUtc = DateTime.UtcNow;
                SubmitBracket(args.Execution.Order.Account, pb);
                WriteOutcome("FILL", pb.IntentId, pb.SignalId,
                    new JObject
                    {
                        ["direction"] = pb.Direction,
                        ["fill_price"] = price,
                        ["quantity"] = qty,
                        ["detail"] = "entry filled in Sim101; "
                            + "stop+target submitted as one OCO bracket"
                    });
                return;
            }

            // Flatten-order fill → the shadow position has exited.
            bool isFlattenFill = (order.Name ?? string.Empty)
                .StartsWith("SHADOW-FLATTEN-");
            // Protective-order fill → the shadow position has exited.
            PendingBracket owner = pending.Values.FirstOrDefault(p =>
                !p.ExitReported
                && ((order.Name ?? string.Empty).StartsWith(
                        "SHADOW-STOP-" + p.IntentId)
                    || (order.Name ?? string.Empty).StartsWith(
                        "SHADOW-TGT-" + p.IntentId)
                    || (isFlattenFill
                        && order.Instrument == p.Instrument)));
            if (owner != null)
            {
                owner.ExitReported = true;
                double points = owner.Direction == "LONG"
                    ? price - owner.EntryFillPrice
                    : owner.EntryFillPrice - price;
                double pnl = Math.Round(
                    points * owner.Instrument.MasterInstrument.PointValue
                    * owner.Quantity, 2);
                WriteOutcome("EXIT", owner.IntentId, owner.SignalId,
                    new JObject
                    {
                        ["exit_price"] = price,
                        ["pnl"] = pnl,
                        ["detail"] = isFlattenFill
                            ? "flatten order filled"
                            : "protective bracket order filled"
                    });
                pending.Remove("SHADOW-" + owner.IntentId);
            }
        }

        private void SubmitBracket(Account sim, PendingBracket pb)
        {
            if (!IsSim(sim))
            {
                WriteOutcome("ALARM", pb.IntentId, pb.SignalId,
                    new JObject { ["detail"] = "account guard failed "
                        + "at bracket submit — position may be "
                        + "unprotected" });
                return;
            }
            OrderAction closeAction = pb.Direction == "LONG"
                ? OrderAction.Sell
                : OrderAction.BuyToCover;
            string oco = "SHADOWOCO-" + Guid.NewGuid().ToString("N");
            Order stop = sim.CreateOrder(
                pb.Instrument, closeAction, OrderType.StopMarket,
                OrderEntry.Automated, TimeInForce.Gtc, pb.Quantity,
                0, pb.StopPrice, oco, "SHADOW-STOP-" + pb.IntentId,
                Core.Globals.MaxDate, null);
            Order target = sim.CreateOrder(
                pb.Instrument, closeAction, OrderType.Limit,
                OrderEntry.Automated, TimeInForce.Gtc, pb.Quantity,
                pb.TargetPrice, 0, oco, "SHADOW-TGT-" + pb.IntentId,
                Core.Globals.MaxDate, null);
            sim.Submit(new[] { stop, target });
            pb.BracketSubmitted = true;
        }

        private void OnOrderUpdate(object sender, OrderEventArgs args)
        {
            if (args.Order == null || !IsSim(args.Order.Account))
                return;
            if (args.Error != ErrorCode.NoError
                || args.OrderState == OrderState.Rejected)
            {
                PendingBracket pb = pending.Values.FirstOrDefault(p =>
                    ("SHADOW-" + p.IntentId) == args.Order.Name);
                WriteOutcome("REJECTION",
                    pb != null ? pb.IntentId : null,
                    pb != null ? pb.SignalId : null,
                    new JObject
                    {
                        ["detail"] = "order rejected: "
                            + args.Order.Name + " — "
                            + (args.ErrorMessage ?? args.OrderState
                                   .ToString()),
                        ["order_name"] = args.Order.Name
                    });
                // Rejections are never retried automatically
                // (design §2.2, hop [7]→[8]).
            }
        }

        // ------------------------------------------------------------------
        // Outcome files — atomic write (tmp + move), the host agent's
        // inbox contract.
        // ------------------------------------------------------------------

        private void WriteOutcome(string kind, string intentId,
                                  string signalId, JObject extra)
        {
            var payload = new JObject
            {
                ["kind"] = kind,
                ["intent_id"] = intentId,
                ["signal_id"] = signalId,
                ["account"] = SimAccountName,
                ["ts"] = DateTime.UtcNow.ToString("o")
            };
            if (extra != null)
                foreach (var pair in extra)
                    payload[pair.Key] = pair.Value;
            string name = "outcome-" + Guid.NewGuid().ToString("N")
                          + ".json";
            string tmp = Path.Combine(outboxDir, name + ".tmp");
            string final = Path.Combine(outboxDir, name);
            File.WriteAllText(tmp, payload.ToString());
            File.Move(tmp, final);
        }
    }
}
