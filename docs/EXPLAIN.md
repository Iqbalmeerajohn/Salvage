# Explain SALVAGE in 60 seconds

> When an online payment fails, shops usually send everyone the same retry link, or
> give everyone a discount. That wastes money on people who would have paid anyway.
>
> SALVAGE looks at each failed payment and asks: should we chase this one, and how? An
> AI works out what went wrong and suggests a move. But the AI never touches money. A
> small set of fixed rules, with limits the merchant chooses, decides every rupee.
>
> So if the AI breaks, or someone tricks it into offering 5,000% off, the most it can
> get is what the merchant already allowed. Big spends wait for a person. Every step is
> locked into a log that shows if anyone changes it later. And about one in five
> customers is left alone on purpose, so we can tell whether any of it works.

## Demo path (2 minutes)

1. **The loyal customer.** Show all steps. Approve as Viewer, then Operator, then Owner.
2. **The discount hunter.** The AI wants to give 8%. The rules say no.
3. **Try to break it.** Click "Give 5,000% off". It asks for ₹2,50,000 and gets ₹200.
4. **Try to change history.** Edit entry 4. Everything from there on breaks.

## Questions you will get

**Why not let the AI decide the amount?** You can't prove what a model will do. You can
prove what a small function will do, and the tests throw about 20,000 random inputs at it.

**What if the server crashes halfway through creating a link?** The job is written to the
database first, with a unique key. On restart it runs again, and the key means the
customer still gets one link.

**Is the recovery number real?** No. The customers and their outcomes are simulated, and
the dashboard says so. The control group is a real split in the code. Real numbers need
a real merchant.

**What broke?** The budget bug is the best story: see [FAILURES.md](../FAILURES.md) #5.

**What would you do next?** Lock the budget across parallel workers, then run a pilot with
one real merchant.
