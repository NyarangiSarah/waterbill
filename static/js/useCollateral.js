/**
 * @method toggleUseCollateralDrawer
 * @description toggle opening and closing use collateral drawer
 * @returns {void}
 */
const toggleUseCollateralDrawer = () => {
  $("#use-cash-collateral").toggleClass("hide-use-collateral-modal");
};
// AUTO uuid

const generateAnotherShortUUID = () => {
  const chars =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  let uuid = "";

  for (let i = 0; i < 8; i++) {
    const randomIndex = Math.floor(Math.random() * chars.length);
    uuid += chars.charAt(randomIndex);
  }

  return uuid;
};

/**
 * @method processCashCollateralOffset
 * @description process cash collateral loan offset
 * @param {string} el - element pressed to process request, in this case the button
 * @returns {void}
 */
const processCashCollateralOffset = (el) => {
  const form = $("#process-collateral-offset-form");
  const data = form.serializeArray();
  const memberId = $('input[name="member_id"]').val();
  // Check form for values less than or equal to zero
  const amount = parseInt(data[0].value);
  if (amount <= 0) {
    const inputName = data[0].name;
    const input = $(`input[name="${inputName}"]`);
    input.addClass("input-error");
    showNotification("error", `Loan amount / amount must be greater than 0`);
    return;
  }

  let use_withdraw_transaction_id = `COMPANY NAME-${generateAnotherShortUUID().toUpperCase()}`;

  if (validData(data, form, ["loan_amount_due_today"])) {
    data.push(
      {
        name: "use_withdraw_transaction_id",
        value: use_withdraw_transaction_id,
      },
      {
        name: "direct_payment_mode",
        value: 4,
      }
    );
    // Submit form data to the server
    const url = `/api/use_collateral/offset/${memberId}`;
    const initial_text = $(el).html();
    $(el)
      .text("Processing offset...")
      .prop("disabled", true)
      .addClass("disabled");
    sendRequest(url, data, "POST")
      .then((message) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification("success", message, 10);
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      })
      .catch((err) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification("error", err, 30);
      });
  }
};

/**
 * @method processUseCollateralForWithdrawal
 * @description process use collateral for withdrawal
 * @param {string} el - element pressed to process request, in this case the button
 * @returns {void}
 */
const processUseCollateralForWithdrawal = (el) => {
  const form = $("#process-collateral-withdrawal-form");
  const data = form.serializeArray();
  const memberId = $('input[name="member_id"]').val();
  const amount_input = $(form).find('input[name="use_withdraw_amount"]');
  // Check form for values less than or equal to zero
  const amount = parseInt(amount_input.val());
  if (amount <= 0) {
    amount_input.addClass("input-error");
    showNotification("error", `Amount must be greater than 0`);
    return;
  }

  let use_withdraw_transaction_id = `COMPANY NAME-${generateAnotherShortUUID().toUpperCase()}`;

  if (validData(data, form)) {
    data.push(
      {
        name: "use_withdraw_transaction_id",
        value: use_withdraw_transaction_id,
      },
      {
        name: "direct_payment_mode",
        value: 4,
      }
    );
    // Submit form data to the server
    const url = `/api/use_collateral/withdraw/${memberId}`;
    const initial_text = $(el).html();
    $(el)
      .text("Processing withdrawal...")
      .prop("disabled", true)
      .addClass("disabled");

    sendRequest(url, data, "POST")
      .then((message) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification("success", message, 10);
        setTimeout(() => {
          window.location.reload();
        }, 2000);
      })
      .catch((err) => {
        $(el)
          .html(initial_text)
          .prop("disabled", false)
          .removeClass("disabled");
        showNotification("error", err, 30);
      });
  }
};
