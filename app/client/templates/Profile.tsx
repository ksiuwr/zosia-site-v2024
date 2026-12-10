import { CenteredContentContainer } from "@client/components/containers/CenteredContentContainer";
import { Layout } from "@client/components/Layout";
import { ProfilePreferencesSection } from "@client/components/profile/preferences/ProfilePreferencesSection";
import { ProfileAccountSection } from "@client/components/profile/ProfileAccountSection";
import { ProfileNavbar } from "@client/components/profile/ProfileNavbar";
import { ProfilePaymentSection } from "@client/components/profile/ProfilePaymentSection";
import { ProfileRoomsSection } from "@client/components/profile/ProfileRoomsSection";
import { useSite } from "@client/utils/site";

import { templates } from "@reactivated";
import React from "react";

export const Template = (props: templates.Profile) => {
  const site = useSite();

  return (
    <Layout>
      <CenteredContentContainer>
        <ProfileNavbar />

        <div className="card card-compact mb-8 bg-base-100 lg:card-normal">
          <div className="card-body">
            {props.zosia && props.preferences && (
              <>
                <ProfilePaymentSection
                  paymentAccepted={props.preferences.payment_accepted}
                  price={props.price}
                  transferTitle={props.transfer_title}
                  account={
                    props.payment_account && {
                      number: props.payment_account.account_number,
                      bank: props.payment_account.account_bank,
                      owner: props.payment_account.account_owner,
                      address: props.payment_account.account_address,
                    }
                  }
                  paymentStart={
                    props.zosia.payment_start
                      ? new Date(props.zosia.payment_start)
                      : null
                  }
                  discountRound={props.preferences.discount_round}
                  isStudent={props.preferences.is_student}
                />
                <div className="divider my-1"></div>
              </>
            )}

            {props.zosia &&
              props.preferences &&
              props.preferences.payment_accepted && (
                <>
                  <ProfileRoomsSection
                    roomName={props.room}
                    roommate={props.roommate}
                    roomingStartTime={new Date(props.rooming_start_time)}
                  />
                  <div className="divider my-1"></div>
                </>
              )}

            {props.zosia && (
              <>
                <ProfilePreferencesSection
                  preferences={{
                    vegetarian: props.preferences?.vegetarian,
                    vegan: props.preferences?.vegan,
                    shirtType: site.showShirtType ? props.shirt_type : "",
                    shirtSize: props.shirt_size,
                    transport: props.preferences?.transport?.name,
                    transportDeparture: props.preferences?.transport
                      ?.departure_time
                      ? new Date(props.preferences?.transport?.departure_time)
                      : undefined,
                    transportBaggage: props.preferences?.transport_baggage,
                    organization: props.organization,
                  }}
                  registrationInfo={{
                    registrationOpen: props.registration_open,
                    registrationOver: props.registration_over,
                    registrationSuspended: props.zosia.registration_suspended,
                    registrationStart: new Date(props.registration_start),
                  }}
                  accomodation={{
                    accomodation: [
                      ["Day 1 - dinner", props.preferences?.dinner_day_1],
                      [
                        "Day 1 - accomodation",
                        props.preferences?.accommodation_day_1,
                      ],
                      ["Day 2 - breakfast", props.preferences?.breakfast_day_2],
                      ["Day 2 - dinner", props.preferences?.dinner_day_2],
                      [
                        "Day 2 - accomodation",
                        props.preferences?.accommodation_day_2,
                      ],
                      ["Day 3 - breakfast", props.preferences?.breakfast_day_3],
                      ["Day 3 - dinner", props.preferences?.dinner_day_3],
                      [
                        "Day 3 - accomodation",
                        props.preferences?.accommodation_day_3,
                      ],
                      ["Day 4 - breakfast", props.preferences?.breakfast_day_4],
                    ],
                  }}
                  userRegistered={Boolean(props.preferences)}
                  enableEditingPreferences={props.enable_editing_preferences}
                />
                <div className="divider my-1"></div>
              </>
            )}

            <ProfileAccountSection />
          </div>
        </div>
      </CenteredContentContainer>
    </Layout>
  );
};
