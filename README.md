# OrderPipelineHomeTask
Order Pipeline

# Take-Home Exercise: The Order Pipeline

Thanks for taking the time to do this. We've designed it to be interesting rather than tedious, and to reflect the kind of problems we actually work on.

## How This Works

* **Build it offline**, on your own machine, over the time box we agreed on.
* **Use whatever tools you want** — including AI coding assistants. We use them too. We're not testing whether you can write code from memory; we're interested in the decisions you make, the system you design, and how you reason about it.
* **You'll present it live.** In the session you'll give us a short walkthrough, demo it running, and we'll dig into how it works and why you built it the way you did. Be ready to defend your choices and talk about what you'd do differently.

There is no single "right" answer. We're far more interested in your judgment and how you think than in whether you ticked a particular box.

---

## The Scenario

You're building the **order pipeline** for a food-delivery platform — the system that takes a customer's order from the moment they hit **"Place Order"** all the way through to **"Delivered."**

In the real world this platform is busy and messy:

* **Orders arrive in bursts.** It's quiet all afternoon, then the dinner rush hits and you're suddenly taking a flood of orders in a few minutes. Tomorrow there's a promotion and it's even worse.
* **Every order moves through a lifecycle.** Roughly:

  `placed → confirmed → being prepared → ready → out for delivery → delivered`

  Orders can also be cancelled or fail along the way. For any given order, these stages obviously have to happen in the right order — an order can't go "out for delivery" before it's been "prepared."
* **Fulfilling an order means talking to flaky downstream systems.** To actually move an order forward, your pipeline has to hand it off to restaurant and courier systems that are slow, sometimes rate-limited, and sometimes just fall over mid-request. These failures are a normal part of life, not an exceptional case.
* **Mistakes cost real money and trust.** If the platform loses an order, a customer is left hungry and angry. If it accidentally processes the same order twice, you might dispatch two couriers or charge someone twice. Neither is acceptable.
* **People need to see what's going on.** The operations and business teams want a live view of the pipeline — how many orders are flowing, how the platform is performing right now, and where things are getting stuck or failing.

Your job is to build a **working system** that models this pipeline and behaves sensibly under these real-world conditions.

---

## What to Build

A full-stack, working system that includes:

### 1. High-Volume Order Ingestion

A way for orders to enter the system at high volume.

### 2. Order Processing Pipeline

The pipeline itself — moving orders through their lifecycle and handing them off to the (flaky) downstream restaurant/courier systems to be fulfilled.

You will need to **simulate those downstream systems**; make them realistically slow and unreliable. They should fail and recover at random.

### 3. Live Business Dashboard

A web UI that shows what's happening in the pipeline as it happens — the kind of view an operations or business team would actually want during a dinner rush.

The dashboard should:

* Update automatically.
* Not require the user to refresh the page.
* Show useful real-time pipeline and business metrics.

### 4. System Observability

A way for you and us to observe the health of the system while it runs.

The system must run entirely on a **single machine**.

We'll run:

```bash
docker-compose up
```

or your equivalent. Clearly document the exact commands required to start the system.

### 5. Load Generator / Simulator

Include a load generator/simulator that can create realistic order traffic.

It should allow us to:

* Increase the order rate.
* Decrease the order rate.
* Simulate a dinner rush on demand.
* Generate realistic bursts of traffic.

You're free to choose your languages, frameworks, datastores, and infrastructure. Pick tools you can defend.

---

## Things to Keep in Mind

We're deliberately not going to tell you how to architect this.

But the scenario above has real consequences, and a good solution takes them seriously.

You don't have to come up with a perfect solution. We're interested in:

* Which consequences you noticed.
* How you reasoned about them.
* The trade-offs you chose.
* How your system behaves under failure.

---

## What You'll Demo in the Session

Please come ready to do these live. They should be quick to trigger if your system is built for them.

### 1. Show the Pipeline Running

Send some orders through and let us watch them move through their lifecycle on the dashboard in real time.

### 2. Cause a Dinner Rush

Crank the load up sharply and show us how the system behaves under a heavy, spiky burst.

### 3. Break Something on Purpose

Kill or degrade part of your system while it's busy, and show us what happens to the orders that were in flight.

We'll be looking for:

* Did any order get lost?
* Did any order get processed twice?
* Did things recover when the failure cleared?

### 4. Show System Health

Show us the health of the system while all of the above is happening.

---

## What We're Evaluating

### Architecture & Judgment

Is the shape of the system appropriate to the problem, and can you justify it?

### Correctness Under Failure

Does it behave well when things go wrong, not just on the happy path?

### Trade-offs

Do you understand the costs of your choices and the alternatives you rejected?

### Communication

Can you explain your system clearly and defend it under questioning?

### Creativity

What did you choose to build, and what nice touches did you add?

---

## Deliverables

* **The code**, in a repository we can clone or a ZIP file.
* **A short README** explaining:

  * How to run the system.
  * How to drive load.
  * How to trigger failures.
  * A brief overview of the architecture.
  * The main decisions and trade-offs you made.
* Please provide the repository/code **one or two days before the assessment**.

---

We're looking forward to seeing what you come up with — including the parts of the problem we didn't think to mention.

**Have fun with it!**
