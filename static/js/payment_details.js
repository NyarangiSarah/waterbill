const openPaymentDrawerInfo = async (el) => {
  const groupName = $(el).data('group_name');
  const groupID = $(el).data('group_id');
  const meetingID = $(el).data('meeting_id');
  $('#payment-details-drawer').toggleClass('hidden');
  $('input#meeting_id').val(meetingID);

  getData(`/api/meetings/${meetingID}/allocations`).then((allocations) => {
    constructMeetingPaymentDrawerDetails(groupName, groupID, meetingID, allocations);
  });
}

const constructMeetingPaymentDrawerDetails = (groupName, groupID, meetingID, allocations) => {
  const groupNameP = $("#payment-details-drawer .group-name");
  const groupCodeP = $("#payment-details-drawer .group-id");
  const meetingP = $("#payment-details-drawer .meeting-id");
  const amountP = $("#payment-details-drawer .allocations-amount span");
  const allocationsContainer = $("#payment-details-drawer .payment-allocations-sections");

  $('#payment-details-drawer #spinner').addClass('hide');
  $('#payment-details-drawer .payment-details-sections').removeClass('hide');

  groupNameP.text(capitalize(groupName));
  groupCodeP.text(groupID);
  meetingP.text(meetingID);
  amountP.text(allocations.reduce((acc, curr) => acc + parseInt(curr.amount), 0));

  if (allocations.length === 0) {
    $('#payment-details-drawer .no-allocations').removeClass('hide');
    $('#payment-details-drawer').toggleClass('hidden');
    return;
  }
  allocationsContainer.empty();
  is_allocated = allocations[0].is_allocated;

  if (is_allocated !== undefined) {
    $('#payment-details-drawer .payment-status').removeClass('hide');
    if (is_allocated) {
      $('#payment-details-drawer form').addClass('hide');
      $('#payment-details-drawer .payment-status').removeClass('pending').addClass('paid');
      $('#payment-details-drawer .payment-status .status-text').text('PAID');
    }
  }

  allocations.forEach(allocation => {
    allocationsContainer.append(
      `<div class="payment-allocations-section flex-row-space-between vert-hor-center" data-id_no="${allocation.id_no || allocation.member.id_no}">
    <div>
      <p class="fs-0-8 bold">${capitalize(allocation.name || allocation.member.name) || '-'}</p>
      <p class="allocation-type fs-0-8 dull-black">${capitalize(getKeyByValue(allocationTypes,
        parseInt(allocation.type || allocation.allocation_type))) || '-'}</p>
    </div>
    <div>
      <p class="allocation-amount pure-blue bold fs-0-8">KES <span>${allocation.amount || '-'}</span></p>
    </div>
  </div>`
    );
  });
}

const togglePaymentOverlay = () => {
  const processPaymentOverlay = $('#process-payment-overlay');
  processPaymentOverlay.toggleClass('hide');
}

const processSTKPush = (el) => {
  const groupID = $("#payment-details-drawer input[name='group_id']").val().trim();
  const receiptID = $("#payment-details-drawer input[name='receipt_id']").val().trim();
  // const meetingID = $("#payment-details-drawer input[name='meeting_id']").val().trim();
  const amountP = $("#payment-details-drawer .allocations-amount span");
  const allocationsData = getPaymentAllocationsData();
  const totalAmount = parseInt(amountP.text().replace(/,/g, ''));

  const mpesaForm = $("#payment-details-drawer #mpesa-stk-push form");
  const data = mpesaForm.serializeArray();

  if (validData(data, mpesaForm)) {
    const phone = mpesaForm.find("input[name='phone']").val();
    const initial_text = $(el).html();

    if (totalAmount === 0) {
      showNotification('error', 'No allocations to pay.');
      return;
    }
    const all_data = {
      group_id: groupID,
      // meeting_id: meetingID,
      receipt_id: receiptID,
      total_amount: totalAmount,
      mpesa_phone: phone,
      allocations: allocationsData,
      mode: 1
    }

    $(el).text('Processing payment...').prop('disabled', true).addClass('disabled');
    const url = `/api/payments/${receiptID}/stk_push/resolve`;
    const processPaymentOverlay = $('#process-payment-overlay');
    processPaymentOverlay.removeClass('hide');

    $.ajax({
      url,
      type: 'POST',
      data: JSON.stringify(all_data),
      contentType: 'application/json',
      success: (data) => {
        processPaymentOverlay.addClass('hide');
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        if (data.success) {
          showNotification('success', data.message);
          // $('#payment-details-drawer .payment-status').removeClass('hide');
        } else {
          showNotification('error', data.message);
        }
      },
      error: (err) => {
        processPaymentOverlay.addClass('hide');
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        showNotification('error', err['responseJSON']['error']);
      }
    });
  }
}

const getPaymentAllocationsData = () => {
  const allocationsContainer = $("#payment-details-drawer .payment-allocations-sections");
  const data = [];

  allocationsContainer.find(".payment-allocations-section").each(function () {
    const allocation_type = parseInt($(this).data("allocation_type"));
    const allocation = {
      id_no: parseInt($(this).data("id_no")),
      amount: parseInt($(this).find(".allocation-amount").text().replace(/,/g, '')), // Remove commas
      type: allocation_type,
    };
    data.push(allocation);
  });

  return data;
}

const checkMeetingAllocationsPaymentStatus = (el) => {
  const receipt_id = $('input#receipt_id').val().trim();
  const initial_text = $(el).html();
  const resolveOverlay = $('#payment-resolve-overlay');
  $(el).text('Checking payment...').prop('disabled', true).addClass('disabled');

  resolveOverlay.removeClass('hide');
  $.ajax({
    url: `/api/payments/${receipt_id}/check_payment_status`,
    type: 'POST',
    success: (response) => {
      resolveOverlay.addClass('hide');
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (response.success) {
        showNotification('success', response.message);
        setTimeout(() => {
          window.location.reload();
        }, 1000);
      }
    },
    error: (error) => {
      resolveOverlay.addClass('hide');
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', error['responseJSON']['error']);
    }
  });
}

/**
 * @method paymentsViaCash
 * @description Process payments made via cash payment
 * @param {object} el - The element that was clicked, in this case the button
 * @returns {void}
 */
const paymentsViaCash = (el) => {
  const receiptID = $("#payment-details-drawer input[name='receipt_id']").val().trim();
  const groupID = $("#payment-details-drawer input[name='group_id']").val().trim();
  const amountP = $("#payment-details-drawer .allocations-amount span");
  // const allocationsData = getPaymentAllocationsData();
  const totalAmount = parseInt(amountP.text().replace(/,/g, ''));

  const cashForm = $("#payment-details-drawer #cash-payment form");
  const data = cashForm.serializeArray();

  const receipt_no = cashForm.find("input[name='receipt-number']").val();
  const phone = cashForm.find("input[name='phone']").val();

  if (validData(data, cashForm)) {
    const amount_input = cashForm.find("input[name='cash-amount']");
    const amount = parseInt(amount_input.val().trim());
    const date = cashForm.find("input[name='date']").val();
    amount_input.removeClass('input-error');

    if (totalAmount !== amount) {
      amount_input.addClass('input-error');
      showNotification('error', 'Amount paid does not match total amount.');
      return;
    }

    const all_data = {
      group_id: parseInt(groupID),
      receipt_id: receiptID, // Id of the current transaction
      total_amount: totalAmount,
      receipt_no, // From the input form
      mpesa_phone: parseInt(phone),
      mode: 0,
      date,
    }
    $(el).text('Processing payment...').prop('disabled', true).addClass('disabled');
    togglePaymentOverlay();

    const url = `/api/payments/${receiptID}/cash_payment/resolve`;

    $.ajax({
      url,
      type: 'POST',
      data: JSON.stringify(all_data),
      contentType: 'application/json',
      success: (data) => {
        togglePaymentOverlay();
        $(el).html('Payment').prop('disabled', false).removeClass('disabled');
        if (data.success) {
          showNotification('success', data.message);
          $('#payment-details-drawer .payment-status').removeClass('hide');
          setTimeout(() => {
            window.location.href = `/payments/${receiptID}`;
          }, 1000);
        } else {
          showNotification('error', data.message);
        }
      },
      error: (err) => {
        togglePaymentOverlay();
        $(el).html('Payment').prop('disabled', false).removeClass('disabled');
      }
    });
  }
}

/**
 * @method resolveMpesaTransaction
 * @description resolve unresolved transactions
 * @param {object} el - The element that was clicked, in this case the button
 * @returns {void}
 */
const resolveMpesaTransaction = (el, transaction_id, business_shortcode, org_balance, unresolved_initiator, date) => {
  const cashForm = $("#resolve-transactions-form");
  const data = cashForm.serializeArray();

  if (validData(data, cashForm)) {
    const id_no = cashForm.find("input[name='id_no']").val();
    // const date = cashForm.find("input[name='date']").val();
    // const transaction_id = cashForm.find("input[name='transaction_id']").val();
    const added_by = cashForm.find("select[name='added_by']").val();
    const unresolved_added_by = (unresolved_initiator === undefined || unresolved_initiator === null || unresolved_initiator === 'None') ? 'No name' : unresolved_initiator;
    const org_acc_balance = (org_balance === undefined || org_balance === null || org_balance === 'None') ? 'N/A' : org_balance;

    data.push(
      {
        name: 'id_no',
        value: id_no
      },
      {
        name: 'date',
        value: date
      },
      {
        name: 'transaction_id',
        value: transaction_id
      },
      {
        name: 'added_by',
        value: added_by
      },
      {
        name: 'business_shortcode',
        value: business_shortcode
      },
      {
        name: 'org_acc_balance',
        value: org_acc_balance
      },
      {
        name: 'unresolved_added_by',
        value: unresolved_added_by
      }
    );

    const initial_text = $(el).html();
    $(el).text('Resolving transaction ...').prop('disabled', true).addClass('disabled');

    const url = '/api/payments/unresolvedmpesa/resolve';

    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      setTimeout(() => {
        window.location.href = `/paymentsresolvedindividual/${transaction_id}`;
      }, 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', message, 10);
    });
  }
}

const deletePayment = (el, receipt_id) => {
  const initial_text = $(el).html();
  $(el).text('Deleting payment...').prop('disabled', true).addClass('disabled');
  const url = `/payments/${receipt_id}`;
  $.ajax({
    url,
    type: 'DELETE',
    success: (data) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', data.message);
        setTimeout(() => {
          history.back();
        }, 1000);
      } else {
        showNotification('error', data.message);
      }
    },
    error: (err) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', err['responseJSON']['error']);
    }
  });
}




// delete resolved / paid transaction
const deleteIndividualTransacton = (el, transaction_id, member_id) => {
  const initial_text = $(el).html();
  $(el).text('Deleting transaction...').prop('disabled', true).addClass('disabled');
  const url = `/payments/deleteindividualtransaction/${transaction_id}`;
  $.ajax({
    url,
    type: 'DELETE',
    success: (data) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', data.message);
        setTimeout(() => {
          window.location.href = `/members/individual/${member_id}/#payments`;
        }, 1000);
        // history.back();
      } else {
        showNotification('error', data.message);
      }
    },
    error: (err) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', err['responseJSON']['error']);
    }
  });
}

// delete unresolved transaction
const deleteUnresolvedTransacton = (el, transaction_id) => {
  const initial_text = $(el).html();
  $(el).text('Deleting transaction...').prop('disabled', true).addClass('disabled');
  const url = `/payments/deleteunresolvedtransaction/${transaction_id}`;
  $.ajax({
    url,
    type: 'DELETE',
    success: (data) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (data.success) {
        showNotification('success', data.message);
        setTimeout(() => {
          window.location.href = `/paymentsunresolvedindividual`;
        }, 1000);
        // history.back();
      } else {
        showNotification('error', data.message);
      }
    },
    error: (err) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', err['responseJSON']['error']);
    }
  });
}


// delete membership fee transaction

function deleteMembershipFee(paymentRefNo, memberId) {
  if (confirm("Are you sure you want to delete this membership fee payment? This action cannot be undone.")) {
      fetch('/delete-membership-fee', {
          method: 'POST',
          headers: {
              'Content-Type': 'application/json',
          },
          body: JSON.stringify({
              paymentRefNo: paymentRefNo,
              memberId: memberId
          }),
      })
      .then(response => response.json())
      .then(data => {
          if (data.success) {
              alert('Membership fee deleted successfully. Member status updated.');
              location.reload(); // Reload the page to reflect changes
          } else {
              alert('Error: ' + data.message);
          }
      })
      .catch((error) => {
          console.error('Error:', error);
          alert('An error occurred while deleting the membership fee.');
      });
  }
}