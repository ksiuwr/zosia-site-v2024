import { getLocalDateTime } from "@client/utils/time";
import React from "react";
import Markdown from "react-markdown";
import { Alert } from "../alert/Alert";

interface PaymentAccount {
  number: string;
  bank: string;
  owner: string;
  address: string;
}

interface ProfilePaymentsSectionProps {
  paymentAccepted: boolean;
  price: number;

  transferTitle: string;
  // null until the organizers open payments
  account: PaymentAccount | null;
  paymentStart: Date | null;

  discountRound: number;
  isStudent: boolean;
}

const accountMarkdown = (
  account: PaymentAccount | null,
  paymentStart: Date | null,
) => {
  if (account) {
    return `Account number: **${account.number}**\\
(Check if bank name is correct: **${account.bank}**)\\
Receiver name: **${account.owner}**\\
Receiver address: **${account.address}**`;
  }

  return paymentStart
    ? `Account number: **will be available on ${getLocalDateTime(paymentStart)}**`
    : "Account number: **will be announced later**";
};

const paymentInformationMarkdown = (
  price: number,
  transferTitle: string,
  account: PaymentAccount | null,
  paymentStart: Date | null,
) => `
Total price: **${price} PLN**\\
Transfer title: **${transferTitle}**\\
${accountMarkdown(account, paymentStart)}
`;

const payWhen = (account: PaymentAccount | null, paymentStart: Date | null) => {
  if (account) {
    return "immediately";
  }
  return paymentStart
    ? `as soon as payments open on ${getLocalDateTime(paymentStart)}`
    : "as soon as the account number is announced";
};

export const ProfilePaymentSection = ({
  paymentAccepted,
  price,
  transferTitle,
  account,
  paymentStart,
  discountRound,
  isStudent,
}: ProfilePaymentsSectionProps) => {
  return (
    <>
      <h2 className="card-title text-lg lg:text-xl">Payment</h2>
      {paymentAccepted ? (
        <Alert type="success">Your payment has been accepted :)</Alert>
      ) : (
        <>
          <div className="prose mb-3">
            <Markdown>
              {paymentInformationMarkdown(
                price,
                transferTitle,
                account,
                paymentStart,
              )}
            </Markdown>
          </div>
          <Alert type="warning">
            <span className="font-bold">IMPORTANT NOTE:</span> Please copy and
            use the provided transfer title! Otherwise, the organizers may not
            guarantee your time bonus for rooming.
          </Alert>
          {discountRound > 0 && isStudent && (
            <Alert type="warning">
              Your total price includes a discount. You should pay for the
              conference {payWhen(account, paymentStart)} so as not to lose your
              discount.
            </Alert>
          )}
          <Alert type="info">
            In accordance with Article 106i(2) and (6) of the Goods and Services
            Tax Act ("Ustawy o podatku od towarów i usług"), an invoice for a
            service is issued at the customer's request if they submit a request
            for it no later than the 15th day of the month following the month
            in which they made the payment (it is not possible to issue a document after
            this date&nbsp;— <span className="font-bold">it may not be feasible to receive an invoice after the end of the camp</span>).
            The service provider's contact details are: kontakt.fwsi@gmail.com
          </Alert>
        </>
      )}
    </>
  );
};
