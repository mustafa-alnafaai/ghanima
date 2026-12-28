import { EpicLabels } from "@/entrypoints/utils/epicLabels.ts";
import { hasPaidOrderButton, OrderReading } from "@/entrypoints/utils/epicOrderTotal.ts";
import { EpicPurchaseDone } from "@/entrypoints/utils/epicPurchaseDone.ts";
import type { ClaimVerificationEvidence } from "@/entrypoints/utils/claimHistory.ts";

// Every outcome closes the tab, an unsolved captcha too: nothing in it would finish the claim, and no
// other tab opens for a game whose tab is open. The captcha warning stays and offers "Try again".

// How the checkout ended: done, out of time, or nothing ordered: a Total row still costing something at the
// deadline ("notFree"), or a checkout that drew only buttons it doesn't know, or showed a paid order's button
// after the free one was clicked ("refused"; see epicOrderTotal.ts).
export type EpicPurchaseEnd =
    | { kind: "done"; evidence: EpicPurchaseDone }
    | { kind: "timeout" }
    | { kind: "notFree"; total: string }
    | { kind: "refused" };

export type EpicClaimEnd = "claimed" | "captchaUnsolved" | "unfinished" | "notFree" | "refused";

export interface EpicClaimEndDeps {
    recordClaimed: (evidence: EpicPurchaseDone) => Promise<void>;
    reportUnfinished: () => Promise<void>;
    reportNotFree: (total: string) => Promise<void>;
    reportRefused: () => Promise<void>;
    closeTab: () => Promise<void>;
}

// What the claim flow itself observed: Epic's confirmation text, its launcher prompt, or "In Library"
// appearing after "Get". This is the store page's confirmation, not an account-library lookup.
export function epicPurchaseVerification(evidence: EpicPurchaseDone): ClaimVerificationEvidence {
    return { result: "verified", method: "epic-confirmation", note: evidence };
}

// A page that already showed "In Library" before any click: verified only when the page also proves
// a signed-in account; an unreadable header leaves it unverified.
export function epicOwnedVerification(isSignedIn: boolean): ClaimVerificationEvidence {
    return {
        result: isSignedIn ? "verified" : "unverified",
        method: "epic-in-library",
        note: isSignedIn ? "In Library" : "sign-in not confirmed",
    };
}

export interface CheckoutPending {
    orderClicked: boolean;
    captchaPending: boolean;
}

// An order already clicked, a captcha still up, or a checkout not drawn yet ran out of time: "Try again" or the
// captcha's own wait can finish it. Epic shows "Pay Now" until its pricing call answers, so only the last
// reading counts, and "Pay Now" without a paid total is a checkout still loading (#386: slow background tabs).
export function purchaseEndAtDeadline(last: OrderReading | null, isCheckoutDrawn: boolean, pending: CheckoutPending): EpicPurchaseEnd {
    if (pending.orderClicked || pending.captchaPending) return { kind: "timeout" };
    if (last?.kind === "notYet" && last.paidTotal !== null) return { kind: "notFree", total: last.paidTotal };
    if (last?.kind === "notYet" && last.paidLabel !== null) return { kind: "timeout" };
    return isCheckoutDrawn ? { kind: "refused" } : { kind: "timeout" };
}

// After the free order's button was clicked, a paid order's button showing up means the order changed.
export function orderAfterClick(checkout: readonly Document[], labels: EpicLabels): "go on" | "stop" {
    return hasPaidOrderButton(checkout, labels) ? "stop" : "go on";
}

export async function finishEpicClaim(
    purchase: EpicPurchaseEnd,
    isCaptchaUp: boolean,
    deps: EpicClaimEndDeps
): Promise<EpicClaimEnd> {
    const end = claimEnd(purchase, isCaptchaUp);
    if (purchase.kind === "notFree") {
        await deps.reportNotFree(purchase.total);
    } else if (end === "refused") {
        await deps.reportRefused();
    } else if (purchase.kind === "done") {
        await deps.recordClaimed(purchase.evidence);
    } else if (end === "captchaUnsolved") {
        console.info('[claimer] The captcha is still unsolved; closing the tab ("Try again" in the popup reopens it)');
    } else {
        await deps.reportUnfinished();
    }
    await deps.closeTab();
    return end;
}

function claimEnd(purchase: EpicPurchaseEnd, isCaptchaUp: boolean): EpicClaimEnd {
    if (purchase.kind === "done") return "claimed";
    if (purchase.kind === "notFree" || purchase.kind === "refused") return purchase.kind;
    return isCaptchaUp ? "captchaUnsolved" : "unfinished";
}
