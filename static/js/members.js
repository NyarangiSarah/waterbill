// Calendar config for DOB datepicker
const dob_date_config = {
  dateFormat: 'd/m/Y',
  minDate: "01.01.1920",
  maxDate: subtractYears(17),
}

$('#dob-date-picker input').flatpickr?.(dob_date_config);

// Calendar config for created at datepicker
const created_at_date_config = {
  dateFormat: 'd/m/Y',
  maxDate: 'today',
}

$('#created-at-date-picker input').flatpickr?.(created_at_date_config);

// CHATTLE ITEMS ROW AND COUNT

const calculateChattleTotals = () => {
  var totalAssetsItemsValue = 0;

  $('.business-chattles-items-row').each(function() {
    var totalAssetsItemsValueAmount = parseFloat($(this).find('.chattles-value').val()) || 0;

    totalAssetsItemsValue += totalAssetsItemsValueAmount;
  });

  $('#totalChattelsValue').text(totalAssetsItemsValue.toFixed(2));
}

/**
 * @method addNewChattleDataRow
 * @description adds a new row field to the assets section
 * @returns {void}
 */
const addNewChattleDataRow = () => {
  var newRow = $('.business-chattles-items-row:first').clone();
  newRow.find('input').val('');
  $('#assets-container').append(newRow);
  calculateChattleTotals();
}

$(document).on('input', '.chattles-value', () => {
  calculateChattleTotals();
});



/**
 * @method addNewAssetDataRow
 * @description adds a new row field to the assets section
 * @returns {void}
 */
const addNewAssetDataRow = () => {
  $('#assets-container').append(
    `<div class="input-fields flex-row-space-between marg-tb-10 w-3">
    <div class="flex-col-left field w-3-margin">
      <label for="name">Asset name</label>
      <input type="text" id="name" />
      <p class="error-txt hide"></p>
    </div>
    <div class="flex-col-left field w-3-margin">
      <label for="county">Value</label>
      <input type="number" id="county" />
      <p class="error-txt hide"></p>
    </div>
    <div class="flex-col-left field w-3-margin">
      <label for="sub-county">Serial NO/Description</label>
      <input type="text" id="sub-county" />
      <p class="error-txt hide"></p>
    </div>
    <div class="delete-entry-container">
      <div class="flex-col-left field delete-entry disabled">
        <i class="fi fi-rs-cross-circle"></i>
      </div>
    </div>
  </div>`);
}

/**
 * @method addNewDependantDataRow
 * @description adds a new row field to the dependants section
 * @returns {void}
 */
const addNewDependantDataRow = () => {
  $('#dependants-container').append(
    `<div class="input-fields flex-row-space-between marg-tb-10 w-2">
      <div class="flex-col-left field w-2-margin">
        <label for="dependant-name">Name</label>
        <input type="text" id="dependant-name" name="dependant-name"/>
        <p class="error-txt hide"></p>
      </div>
      <div class="flex-col-left field w-2-margin">
        <label for="age">Age</label>
        <input type="number" id="age" name="age"/>
        <p class="error-txt hide"></p>
      </div>
      <div class="delete-entry-container">
        <div class="flex-col-left field delete-entry" onclick="removeRowEntryStep2(this);">
          <i class="fi fi-rs-cross-circle"></i>
        </div>
      </div>
    </div>`);
}

// C.O.S ROW AND COUNT

const calculateCOSTotals = () => {
  var totalCosPerStockCycle = 0;
  var totalCosDailyCostOfSales = 0;
  var totalSalesPerStockCycle = 0;
  var totalSalesDaily = 0;
  var totalDGP = 0;

  $('.cos-container-row').each(function() {
    var totalCosPerStockCycleAmount = parseFloat($(this).find('.cos-per-stock-cycle').val()) || 0;
    var totalCosDailyCostOfSalesAmount = parseFloat($(this).find('.cos-daily-cost-of-sales').val()) || 0;
    var totalSalesPerStockCycleAmount = parseFloat($(this).find('.sales-per-stock-cycle').val()) || 0;
    var totalSalesDailyAmount = parseFloat($(this).find('.sales-daily').val()) || 0;
    var totalDGPAmount = parseFloat($(this).find('.dgp').val()) || 0;

    totalCosPerStockCycle += totalCosPerStockCycleAmount;
    totalCosDailyCostOfSales += totalCosDailyCostOfSalesAmount;
    totalSalesPerStockCycle += totalSalesPerStockCycleAmount;
    totalSalesDaily += totalSalesDailyAmount;
    totalDGP += totalDGPAmount;
  });

  $('#totalCosPerStockCycle').text(totalCosPerStockCycle.toFixed(2));
  $('#totalCosDailyCostOfSales').text(totalCosDailyCostOfSales.toFixed(2));
  $('#totalSalesPerStockCycle').text(totalSalesPerStockCycle.toFixed(2));
  $('#totalSalesDaily').text(totalSalesDaily.toFixed(2));
  $('#totalDGP').text(totalDGP.toFixed(2));
}

/**
 * @method addNewCostOfSalesRow
 * @description adds a cost of sales row section
 * @returns {void}
 */
const addNewCostOfSalesRow = () => {
  var newRow = $('.cos-container-row:first').clone();
  newRow.find('input').val('');
  $('#cost-of-sales-and-sales-container').append(newRow);
  calculateCOSTotals();
}

// Auto fill (cos sales pers stock cycle) (daily cos) (daily sales) (daily gross profit) fields and calculate TOTALs VALUE FIELDS
$('#cost-of-sales-and-sales-container').on('input', '.cos-buying-price, .cos-quantity, .cos-stock-cycle-days, .sales-selling-per-item, .sales-per-stock-cycle', function() {
  const $thisRow = $(this).closest('.cos-container-row'); // Get the current row
  // Calculate fields within the current row
  calculateTotalCostOfSalesPerStockCycle($thisRow);
  calculateTotalDailyCostOfSales($thisRow);
  calculateTotalSalesPerStockCycle($thisRow);
  calculateTotalDailySales($thisRow);
  calculateDailyGrossProfit($thisRow);
  // totals
  calculateCOSTotals();
});

// Function to calculate total cost of sales per stock cycle
const calculateTotalCostOfSalesPerStockCycle = ($row) => {
  const buyingPrice = parseFloat($row.find('.cos-buying-price').val());
  const quantity = parseFloat($row.find('.cos-quantity').val());
  const totalCostOfSalesPerStockCycle = buyingPrice * quantity;
  $row.find('.cos-per-stock-cycle').val(totalCostOfSalesPerStockCycle.toFixed(2)); // Format to 2 decimal places
}
// Function to calculate total daily cost of sales
const calculateTotalDailyCostOfSales = ($row) => {
  const totalCostOfSalesPerStockCycle = parseFloat($row.find('.cos-per-stock-cycle').val());
  const stockCycleDays = parseFloat($row.find('.cos-stock-cycle-days').val());
  const totalDailyCostOfSales = totalCostOfSalesPerStockCycle / stockCycleDays;
  $row.find('.cos-daily-cost-of-sales').val(totalDailyCostOfSales.toFixed(2));
}
// Function to calculate total sales per stock cycle
const calculateTotalSalesPerStockCycle = ($row) => {
  const totalSellingPricePerItem = parseFloat($row.find('.sales-selling-per-item').val());
  const quantity = parseFloat($row.find('.cos-quantity').val());
  const totalSalesPerStockCycle = totalSellingPricePerItem * quantity;
  $row.find('.sales-per-stock-cycle').val(totalSalesPerStockCycle.toFixed(2));
}
// Function to calculate total daily sales
const calculateTotalDailySales = ($row) => {
  const totalSalesPerStockCycle = parseFloat($row.find('.sales-per-stock-cycle').val());
  const stockCycleDays = parseFloat($row.find('.cos-stock-cycle-days').val());
  const totalDailySales = totalSalesPerStockCycle / stockCycleDays;
  $row.find('.sales-daily').val(totalDailySales.toFixed(2));
}
// Function to calculate daily gross profit
const calculateDailyGrossProfit = ($row) => {
  const totalDailySales = parseFloat($row.find('.sales-daily').val());
  const totalDailyCostOfSales = parseFloat($row.find('.cos-daily-cost-of-sales').val());
  const dailyGrossProfit = totalDailySales - totalDailyCostOfSales;
  $row.find('.dgp').val(dailyGrossProfit.toFixed(2));
}

// ADD EXPENSES ROW AND COUNT

const calculateExpensesTotals = () => {
  // var totalAmount = 0;
  var totalDNE = 0;

  $('.expenses-row').each(function() {
    // var amount = parseFloat($(this).find('.expense-amount').val()) || 0;
    var dne = parseFloat($(this).find('.expense-dne').val()) || 0;

    // totalAmount += amount;
    totalDNE += dne;
  });

  // $('#totalExpenseAmount').text(totalAmount.toFixed(2));
  let dailyGrossProit = parseFloat($('#totalDGP').text());
  let dailyNetExpense = totalDNE;
  let calcTotalDNE = dailyGrossProit.toFixed(2) - dailyNetExpense.toFixed(2);

  $('#totalDNP').text((calcTotalDNE).toFixed(2));
  $('#totalWNP').text((calcTotalDNE * 6).toFixed(2));
  $('#totalMNP').text((calcTotalDNE * 26).toFixed(2));

}

/**
 * @method addNewExpensesRow
 * @description adds a new expenses row section
 * @returns {void}
 */
const addNewExpensesRow = () => {
  var newRow = $('.expenses-row:first').clone();
  newRow.find('input').val('');
  $('#expenses-container').append(newRow);
  calculateExpensesTotals();
}

// Auto fill (daily expense amount) fields and calculate TOTALs VALUE FIELDS
$('#expenses-container').on('input', '.expense-amount, .expense-freq-in-days, .expense-dne', function() {
  const $thisRow = $(this).closest('.expenses-row'); // Get the current row
  // Calculate fields within the current row
  calculateDailyExpenses($thisRow);
  // total value
  calculateExpensesTotals();
});

const calculateDailyExpenses = ($row) => {
  const amount = parseFloat($row.find('.expense-amount').val());
  const freqInDays = parseFloat($row.find('.expense-freq-in-days').val());
  const totalDailyExpense = amount / freqInDays;
  $row.find('.expense-dne').val(totalDailyExpense.toFixed(2)); // Format to 2 decimal places
}

// PERISHABLES ROW AND COUNT

const calculatePerishablesTotals = () => {
  var totalPerishableStockValue = 0;

  $('.perishable-stock-row').each(function() {
    var totalPerishableStockValueAmount = parseFloat($(this).find('.perishable-stock-value').val()) || 0;

    totalPerishableStockValue += totalPerishableStockValueAmount;
  });

  $('#totalPerishableStockValue').text(totalPerishableStockValue.toFixed(2));
}

/**
 * @method addNewPerishableStockDataRow
 * @description adds a new perishable stock row section
 * @returns {void}
 */
const addNewPerishableStockDataRow = () => {
  var newRow = $('.perishable-stock-row:first').clone();
  newRow.find('input').val('');
  $('#perishable-stock-container').append(newRow);
  calculatePerishablesTotals();
}

// Auto fill (Total perishable stock) fields and calculate TOTALs VALUE FIELDS
$('#perishable-stock-container').on('input', '.perishable-stock-quantity, .perishable-stock-ppu, .perishable-stock-value', function() {
  const $thisRow = $(this).closest('.perishable-stock-row'); // Get the current row
  // Calculate fields within the current row
  calculateTotalPerishableStock($thisRow);
  // total val
  calculatePerishablesTotals();
});

const calculateTotalPerishableStock = ($row) => {
  const ppu = parseFloat($row.find('.perishable-stock-ppu').val());
  const quantity = parseFloat($row.find('.perishable-stock-quantity').val());
  const totalPerishableStock = ppu * quantity;
  $row.find('.perishable-stock-value').val(totalPerishableStock.toFixed(2)); // Format to 2 decimal places
}

// NON PERISHABLES ROW AND COUNT

const calculateNonPerishablesTotals = () => {
  var totalNonPerishableStockValue = 0;

  $('.non-perishable-stock-row').each(function() {
    var totalNonPerishableStockValueAmount = parseFloat($(this).find('.non-perishable-stock-value').val()) || 0;

    totalNonPerishableStockValue += totalNonPerishableStockValueAmount;
  });

  $('#totalNonPerishableStockValue').text(totalNonPerishableStockValue.toFixed(2));
}

/**
 * @method addNonNewPerishableStockDataRow
 * @description adds a new non perishable stock row section
 * @returns {void}
 */
const addNonNewPerishableStockDataRow = () => {
  var newRow = $('.non-perishable-stock-row:first').clone();
  newRow.find('input').val('');
  $('#non-perishable-stock-container').append(newRow);
  calculateNonPerishablesTotals();
}

// Auto fill (Total perishable stock) fields and calculate TOTALs VALUE FIELDS
$('#non-perishable-stock-container').on('input', '.non-perishable-stock-quantity, .non-perishable-stock-ppu, .non-perishable-stock-value', function() {
  const $thisRow = $(this).closest('.non-perishable-stock-row'); // Get the current row
  // Calculate fields within the current row
  calculateTotalNonPerishableStock($thisRow);
  // total val
  calculateNonPerishablesTotals();
});

const calculateTotalNonPerishableStock = ($row) => {
  const ppu = parseFloat($row.find('.non-perishable-stock-ppu').val());
  const quantity = parseFloat($row.find('.non-perishable-stock-quantity').val());
  const totalNonPerishableStock = ppu * quantity;
  $row.find('.non-perishable-stock-value').val(totalNonPerishableStock.toFixed(2)); // Format to 2 decimal places
}

// BUSINESS ASSET ITEMS ROW AND COUNT

const calculateBusinessAssetItemsTotals = () => {
  var totalAssetsItemsValue = 0;

  $('.business-assets-items-row').each(function() {
    var totalAssetsItemsValueAmount = parseFloat($(this).find('.assets-items-value').val()) || 0;

    totalAssetsItemsValue += totalAssetsItemsValueAmount;
  });

  $('#totalAssetsItemsValue').text(totalAssetsItemsValue.toFixed(2));
}

/**
 * @method addNewAssetsItemsDataRow
 * @description adds a new assets items row section
 * @returns {void}
 */
const addNewAssetsItemsDataRow = () => {
  var newRow = $('.business-assets-items-row:first').clone();
  newRow.find('input').val('');
  $('#assets-items-container').append(newRow);
  calculateBusinessAssetItemsTotals();
}

// Auto fill (Total perishable stock) fields and calculate TOTAL VALUE FIELDS
$('#assets-items-container').on('input', '.assets-items-quantity, .assets-items-ppu, .assets-items-value', function() {
  const $thisRow = $(this).closest('.business-assets-items-row'); // Get the current row
  // Calculate fields within the current row
  calculateBusinessAssetsTotals($thisRow);
  // total val
  calculateBusinessAssetItemsTotals();
});

const calculateBusinessAssetsTotals = ($row) => {
  const ppu = parseFloat($row.find('.assets-items-ppu').val());
  const quantity = parseFloat($row.find('.assets-items-quantity').val());
  const totalBusinessAssestsTotal = ppu * quantity;
  $row.find('.assets-items-value').val(totalBusinessAssestsTotal.toFixed(2)); // Format to 2 decimal places
}

// initial TOTALS CALCULATION
// $(document).on('input', '.cos-per-stock-cycle, .cos-daily-cost-of-sales, .sales-per-stock-cycle, .sales-daily, .dgp', () => {
//   calculateCOSTotals();
// });
// $(document).on('input', '.expense-amount, .expense-dne', () => {
//   calculateExpensesTotals();
// });
// $(document).on('input', '.perishable-stock-value', () => {
//   calculatePerishablesTotals();
// });
// $(document).on('input', '.non-perishable-stock-value', () => {
//   calculateNonPerishablesTotals();
// });
// $(document).on('input', '.assets-items-value', () => {
//   calculateBusinessAssetItemsTotals();
// });
// /**
//  * @method addNewImageRow
//  * @description adds a new image row section
//  * @returns {void}
//  */
// const addNewImageRow = () => {
//   $('#important-imgs-attatch').append(
//     `<div class="input-fields flex-row-space-between marg-tb-10 w-2">
//     <div class="flex-col-left field">
//       <input type="text" id="name_image" name="name_image" placeholder="Name image eg. Rent receipt" />
//       <p class="error-txt hide"></p>
//     </div>
//     <div class="flex-col-left field">
//       <label class="file">
//         <input type="file" id="attachment_img" name="attachment_img" accept="image/*"
//           onchange="return fileValidation(this);" />
//         <span class="file-custom"></span>
//       </label>
//       <div class="image-preview"></div>
//     </div>
//   </div>`);
// }

// GROUP MEMBER CREATION PROCESSES
const member_creation_form = $('#member-creation-form');
const member_id = $(member_creation_form).find('input[name=member_id]').val();

/**
 * @method validateStep1
 * @description Validates the first step of the member creation process
 * @returns {void}
 */
const validateStep1 = () => {
  const data = member_creation_form.serializeArray();
  const step1_filter = ['surname', 'full_name', 'phone', 'id_no', 'alias', 'town', 'postal_code', 'po_box', 'marital_status', 'gender', 'dob', 'created_at'];
  const filtered_data = data.filter((x) => step1_filter.includes(x.name));
  const names = data.map(x => x.name);
  let radio_box_errors = false;

  if (!names.includes('marital_status')) {
    $('#marital-status-fieldset').addClass('input-error');
    radio_box_errors = true;
  } else {
    $('#marital-status-fieldset').removeClass('input-error')
    radio_box_errors = false;
  }

  if (!names.includes('gender')) {
    $('#gender-fieldset').addClass('input-error');
    radio_box_errors = true;
  } else {
    $('#gender-fieldset').removeClass('input-error')
    radio_box_errors = false;
  }
  if (validData(filtered_data, member_creation_form) && !radio_box_errors) {
    toggleSavingIndicatorOverlay();

    $.ajax({
      url: `/members/new/${member_id}/step/1`,
      type: 'POST',
      data,
      success: (response) => {
        toggleSavingIndicatorOverlay();
        if (response.success) {
          showNotification('success', response.message, 5);
          window.location.hash = '#step-2';
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

/**
 * @method validateStep2
 * @description Validates the second step of the member creation process
 * @returns {void}
 */
const validateStep2 = () => {
  const data = member_creation_form.serializeArray();
  const step2_filter = ['county', 'village', 'building_name',
    'floor_no', 'door_no', 'location_description'];
  const filtered_data = data.filter((x) => step2_filter.includes(x.name));
  if (validData(filtered_data, member_creation_form, ['floor_no', 'door_no'])) {
    toggleSavingIndicatorOverlay();

    $.ajax({
      url: `/members/new/${member_id}/step/2`,
      type: 'POST',
      data,
      success: (response) => {
        toggleSavingIndicatorOverlay();
        if (response.success) {
          showNotification('success', response.message, 5);
          window.location.hash = '#step-3';
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

const dependants_data = [];

/**
 * @method validateStep3
 * @description Validates the third step of the member creation process
 * @returns {void}
 */
const validateStep3 = () => {
  const dependants_container = $('#dependants-container');
  const dependants = dependants_container.children();
  let has_errors = false;

  dependants_data.length = 0;
  dependants.each((index, element) => {
    const name_input = $(element).find('input')[0];
    const age_input = $(element).find('input')[1];
    const name_input_error = $(name_input).parent().find('.error-txt');
    const age_input_error = $(age_input).parent().find('.error-txt');

    $(name_input).removeClass('input-error');
    $(age_input).removeClass('input-error');
    $(name_input_error).addClass('hide');
    $(age_input_error).addClass('hide');

    if ($(name_input).val().trim() === '') {
      $(name_input).addClass('input-error');
      $(name_input_error).removeClass('hide');
      $(name_input_error).text('Please enter a name');
      has_errors = true;
    }
    if ($(age_input).val().trim() === '') {
      $(age_input).addClass('input-error');
      $(age_input_error).removeClass('hide');
      $(age_input_error).text('Please enter an age');
      has_errors = true;
    }

    dependants_data.push({
      name: $(name_input).val(),
      age: $(age_input).val()
    });
  });

  const data = member_creation_form.serializeArray();
  const step3_filter = ['next_of_kin_name', 'next_of_kin_location', 'next_of_kin_phone', 'next_of_kin_relationship'];
  const filtered_data = data.filter((x) => step3_filter.includes(x.name));
  if (validData(filtered_data, member_creation_form) && !has_errors) {
    toggleSavingIndicatorOverlay();
    filtered_data.push({
      name: 'dependants',
      value: JSON.stringify(dependants_data)
    });
    $.ajax({
      url: `/members/new/${member_id}/step/3`,
      type: 'POST',
      data: filtered_data,
      success: (response) => {
        toggleSavingIndicatorOverlay();
        if (response.success) {
          showNotification('success', response.message, 5);
          window.location.hash = '#step-4';
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

const assets_data = [];

/**
 * @method validateStep4
 * @description Validates the fourth step of the member creation process
 * @returns {void}
 */
const validateStep4 = () => {
  const data = member_creation_form.serializeArray();
  const step4_filter = ['business_name', 'business_type', 'start_year', 'employees_no',
    'business_town', 'business_location'];
  const filtered_data = data.filter((x) => step4_filter.includes(x.name));
  const assets_container = $('#assets-container');
  const assets = assets_container.children();
  let has_errors = false;

  assets_data.length = 0;
  //check assets data
  assets.each((index, element) => {
    const name_input = $(element).find('input')[0];
    const value_input = $(element).find('input')[1];
    const description_input = $(element).find('input')[2];
    const name_input_error = $(name_input).parent().find('.error-txt');
    const age_input_error = $(value_input).parent().find('.error-txt');
    const description_input_error = $(description_input).parent().find('.error-txt');

    $(name_input).removeClass('input-error');
    $(value_input).removeClass('input-error');
    $(description_input).removeClass('input-error');

    $(name_input_error).addClass('hide');
    $(age_input_error).addClass('hide');
    $(description_input_error).addClass('hide');

    if ($(name_input).val().trim() === '') {
      $(name_input).addClass('input-error');
      $(name_input_error).removeClass('hide');
      $(name_input_error).text('Please enter a name');
      has_errors = true;
    }
    if ($(value_input).val().trim() === '') {
      $(value_input).addClass('input-error');
      $(age_input_error).removeClass('hide');
      $(age_input_error).text('Please enter an age');
      has_errors = true;
    }
    if ($(description_input).val().trim() === '') {
      $(description_input).addClass('input-error');
      $(description_input_error).removeClass('hide');
      $(description_input_error).text('Please enter a description');
      has_errors = true;
    }

    assets_data.push({
      name: $(name_input).val(),
      value: $(value_input).val(),
      description: $(description_input).val()
    });
  });

  // check radio boxes
  const names = data.map(x => x.name);
  let radio_box_errors = false;

  if (!names.includes('business_owner')) {
    $('#business-owner-fieldset').addClass('input-error');
    radio_box_errors = true;
  } else {
    $('#business-owner-fieldset').removeClass('input-error')
    radio_box_errors = false;
  }

  if (!names.includes('is_licensed')) {
    $('#licensed-fieldset').addClass('input-error');
    radio_box_errors = true;
  } else {
    $('#licensed-fieldset').removeClass('input-error')
    radio_box_errors = false;
  }

  // check if there are errors in the rest of form
  if (validData(filtered_data, member_creation_form) && !has_errors && !radio_box_errors) {
    window.location.hash = '#step-5';
    toggleSavingIndicatorOverlay();

    filtered_data.push(
      {
        name: 'assets',
        value: JSON.stringify(assets_data)
      },
      {
        name: 'is_licensed',
        value: $('input[name="is_licensed"]:checked').val()
      },
      {
        name: 'business_owner',
        value: $('input[name="business_owner"]:checked').val()
      }, {
        name: 'business_gprs_coordinates',
        value: member_creation_form.find("input[name='business_gprs_coordinates']").val()
      }
    );
    $.ajax({
      url: `/members/new/${member_id}/step/4`,
      type: 'POST',
      data: filtered_data,
      success: (response) => {
        toggleSavingIndicatorOverlay();
        if (response.success) {
          showNotification('success', response.message, 5);
          window.location.hash = '#step-5';
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}


/**
 * @method saveMemberUploadFiles
 * @param {Element} el - The element that triggered the event, in this case the button being clicked
 * @description saves the files uploaded by the user
 * @returns {void}
 */
const saveMemberUploadFiles = (el, member_id, page = null) => {
  const id_back_file = $('#id_back')[0].files[0];
  const id_front_file = $('#id_front')[0].files[0];
  const profile_pic = $('#profile_pic')[0].files[0];
  const formData = new FormData();
  const initial_text = $(el).html();

  const images = [$('#id_back'), $('#id_front'), $('#profile_pic')];
  let has_errors = false;
  images.forEach((image) => {
    const img = $(image)[0].files[0];
    $(image).removeClass('input-error');
    if (img && img.size > 800000) {
      showNotification('error', 'Image size should not exceed 800Kb');
      image.addClass('input-error');
      has_errors = true;
    }
    if (page === 'register' || page !== null) {
      if (img === undefined) {
        showNotification('error', 'Upload all files to continue');
        $(image).addClass('input-error');
        has_errors = true;
      }
    }
  });

  if (has_errors) {
    return;
  }

  formData.append('id_back', id_back_file);
  formData.append('id_front', id_front_file);
  formData.append('profile_pic', profile_pic);

  $(el).html('Uploading files...').prop('disabled', true).addClass('disabled');
  toggleSavingIndicatorOverlay();
  $.ajax({
    url: `/members/${member_id}/uploads/`,
    type: 'POST',
    data: formData,
    contentType: false,
    cache: false,
    processData: false,
    success: (response) => {
      toggleSavingIndicatorOverlay();

      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (response.success) {
        showNotification('success', response['message']);
        setTimeout(() => {
          window.location.href = `/members/${response['payload']['id']}`
        }, 1000);
      } else {
        showNotification('error', response.message);
      }
    },
    error: (error) => {
      toggleSavingIndicatorOverlay();
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', error['responseJSON']['error']);
    }
  });
}

// INDIVIDUAL MEMBER CREATION PROCESS

/**
 * @method validateIndividualStep1
 * @description Validates the first step of individual member creation process
 * @returns {void}
 */
const validateIndividualStep1 = (el) => {
  // Form data
  const data = member_creation_form.serializeArray();
  const step1_filter = ['surname', 'other_names', 'id_no', 'phone', 'alias', 'postal_code', 'marital_status', 'gender', 'dob', 'created_at', 'branch_id', 'team_id'];
  const filtered_data = data.filter((x) => step1_filter.includes(x.name));
  const names = data.map(x => x.name);
  
  // Check if the member is being created from a lead
  const fromLeadInput = document.querySelector('input[name="from_lead"]');
  // console.log(fromLeadInput);
  // console.log(`Form Lead Input ${fromLeadInput}`);
  const fromLead = fromLeadInput ? fromLeadInput.value === 'true' : false; // Check if the input exists
  // console.log(`From Lead ${fromLead}`);
  const urlParams = new URLSearchParams(window.location.search);
  const leadId = urlParams.get('lead_id') || document.querySelector('input[name="lead_id"]').value || null;
  // console.log(`Lead ID found ${leadId}`);

  let radio_box_errors = false;

  // Validate required fields
  if (!filtered_data.some(x => x.name === 'surname')) {
      $('#marital-status-fieldset').addClass('input-error');
      radio_box_errors = true;
  } else {
      $('#marital-status-fieldset').removeClass('input-error');
  }

  if (!names.includes('gender')) {
      $('#gender-fieldset').addClass('input-error');
      radio_box_errors = true;
  } else {
      $('#gender-fieldset').removeClass('input-error');
  }

  // Add more validation as needed...

  if (validData(filtered_data, member_creation_form, ['po_box', 'postal_code']) && !radio_box_errors) {
      toggleSavingIndicatorOverlay();

      let url_to_ajax = (member_id === undefined || member_id === null || member_id === "") ? '/members/createnewindividual' : `/members/createnewindividual/${member_id}/step/1`;

      $.ajax({
          url: url_to_ajax,
          type: 'POST',
          data,
          success: (response) => {
              toggleSavingIndicatorOverlay();
              if (response.success) {
                  showNotification('success', response.message, 5);

                  // If the member is created from a lead, update the lead status
                  if (fromLead && leadId) {
                      updateLeadStatus(leadId, 'onboarded');  // Call a function to update the lead status
                  }

                  // Redirect to the next step
                  if (member_id === undefined || member_id === null || member_id === "") {
                      window.location.href = `/members/newmember/${response.payload.id}/#step-2`;
                  } else {
                      window.location.hash = '#step-2';
                  }
              } else {
                  showNotification('error', response.message);
              }
          },
          error: (error) => {
              toggleSavingIndicatorOverlay();
              showNotification('error', error['responseJSON']['error']);
          }
      });
  }
}

// Function to update lead status
const updateLeadStatus = (leadId, status) => {  
$.ajax({
    url: `/api/marketing/updateleadstatus/${leadId}`,  // Adjust the URL as needed
    type: 'POST',
    contentType: 'application/json',  // Set the content type to application/json
    data: JSON.stringify({ status: status }),  // Send data as JSON
    success: (response) => {
        if (response.success) {
            console.log('Lead status updated successfully');
        } else {
            console.error('Failed to update lead status:', response.message);
        }
    },
    error: (error) => {
        console.error('Error updating lead status:', error);
    }
});
}

/**
 * @method editIndividualStep1
 * @description Validates the first step of individual member edit process
 * @returns {void}
 */
const editIndividualStep1 = (el) => {
  // form data
  const data = member_creation_form.serializeArray();
  const step1_filter = ['surname', 'other_names', 'id_no', 'phone', 'alias', 'postal_code', 'po_box', 'marital_status', 'gender', 'dob', 'created_at', 'branch_id', 'team_id'];
  const filtered_data = data.filter((x) => step1_filter.includes(x.name));
  const names = data.map(x => x.name);
  let radio_box_errors = false;

  if (!names.includes('marital_status')) {
    $('#marital-status-fieldset').addClass('input-error');
    radio_box_errors = true;
  } else {
    $('#marital-status-fieldset').removeClass('input-error')
    radio_box_errors = false;
  }
  if (!names.includes('gender')) {
    $('#gender-fieldset').addClass('input-error');
    radio_box_errors = true;
  } else {
    $('#gender-fieldset').removeClass('input-error')
    radio_box_errors = false;
  }

  if (validData(filtered_data, member_creation_form, ['po_box', 'postal_code']) && !radio_box_errors) {
    toggleSavingIndicatorOverlay();

    let url_to_ajax = (member_id === undefined || member_id === null || member_id === "") ? '/members/createnewindividual' : `/members/createnewindividual/${member_id}/step/1`;
    
    $.ajax({
      url: url_to_ajax,
      type: 'POST',
      data,
      success: (response) => {
        toggleSavingIndicatorOverlay();
        if (response.success) {
          showNotification('success', response.message, 5);
          
          if (member_id === undefined || member_id === null || member_id === "") {
            window.location.href = `/members/newmember/${response.payload.id}/#step-2`;
          } else {
            window.location.hash = '#step-2';
          }
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

/**
 * @method validateIndividualStep2
 * @description Validates the second step of the individual member creation process
 * @returns {void}
 */
const validateIndividualStep2 = () => {
  const data = member_creation_form.serializeArray();
  const step2_filter = ['town', 'county', 'village', 'building_name', 'floor_no', 'door_no', 'location_description'];

  const filtered_data = data.filter((x) => step2_filter.includes(x.name));

  if (validData(filtered_data, member_creation_form, ['floor_no', 'door_no'])) {
    toggleSavingIndicatorOverlay();
    data.push(
      // {
      //   name: 'indi_long_gprs_coordinates',
      //   value: member_creation_form.find("input[name='indi_long_gprs_coordinates']").val()
      // }, {
      //   name: 'indi_lat_gprs_coordinates',
      //   value: member_creation_form.find("input[name='indi_lat_gprs_coordinates']").val()
      // }
    );

    $.ajax({
      url: `/members/createnewindividual/${member_id}/step/2`,
      type: 'POST',
      data,
      success: (response) => {
        toggleSavingIndicatorOverlay();
        if (response.success) {
          showNotification('success', response.message, 5);
          window.location.hash = '#step-3';
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

/**
 * @method validateIndividualStep3
 * @description Validates individual member third step of the member creation process
 * @returns {void}
 */
const validateIndividualStep3 = () => {
  const dependants_container = $('#dependants-container');
  const dependants = dependants_container.children();
  let has_errors = false;

  dependants_data.length = 0;
  dependants.each((index, element) => {
    const name_input = $(element).find('input')[0];
    const age_input = $(element).find('input')[1];
    const name_input_error = $(name_input).parent().find('.error-txt');
    const age_input_error = $(age_input).parent().find('.error-txt');

    $(name_input).removeClass('input-error');
    $(age_input).removeClass('input-error');
    $(name_input_error).addClass('hide');
    $(age_input_error).addClass('hide');

    if ($(name_input).val().trim() === '') {
      $(name_input).addClass('input-error');
      $(name_input_error).removeClass('hide');
      $(name_input_error).text('Please enter a name');
      has_errors = true;
    }
    if ($(age_input).val().trim() === '') {
      $(age_input).addClass('input-error');
      $(age_input_error).removeClass('hide');
      $(age_input_error).text('Please enter an age');
      has_errors = true;
    }

    dependants_data.push({
      name: $(name_input).val(),
      age: $(age_input).val()
    });
  });

  const data = member_creation_form.serializeArray();
  const step3_filter = ['next_of_kin_name', 'next_of_kin_location', 'next_of_kin_phone', 'next_of_kin_relationship'];
  const filtered_data = data.filter((x) => step3_filter.includes(x.name));
  if (validData(filtered_data, member_creation_form) && !has_errors) {
    toggleSavingIndicatorOverlay();
    filtered_data.push({
      name: 'dependants',
      value: JSON.stringify(dependants_data)
    });

    $.ajax({
      url: `/members/createnewindividual/${member_id}/step/3`,
      type: 'POST',
      data: filtered_data,
      success: (response) => {
        toggleSavingIndicatorOverlay();
        if (response.success) {
          showNotification('success', response.message, 5);
          window.location.hash = '#step-4';
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}



/**
 * @method validateIndividualStep4
 * @description Validates the fourth step of the individual member creation process
 * @returns {void}
 */
const validateIndividualStep4 = (el) => {
  const data = $('#member-creation-form').serializeArray();
  const step4_filter = [
    'income_source',
    'employer_name', 'payroll_no', 'salary_bank', 'salary_account_name', 'salary_account_no', 'salary_account_branch',
    'work_county', 'work_sub_county', 'employment_terms', 'contract_expiry',
    'business_name', 'business_type', 'start_year', 'employees_no', 'business_town', 'business_location',
    'business_owner', 'is_licensed', 'is_registered',
    'director-name[]', 'director-id[]', 'director-kra-pin[]', 'director-address[]', 'director-phone[]',
    'partner-name[]', 'partner-id[]', 'partner-kra-pin[]', 'partner-address[]', 'partner-phone[]',
    'registration_date', 'certificate_number', 'expiry_date', 'license_agency', 'license_number',
    'other_license', 'license-type[]', 'license-number[]', 'expiry-date[]'
  ];
  const filtered_data = data.filter((x) => step4_filter.includes(x.name));

  let has_errors = false;
  const income_source = $('input[name="income_source"]:checked').val();
  const business_owner = $('input[name="business_owner"]:checked').val();
  const is_licensed = $('input[name="is_licensed"]:checked').val();
  const other_license = $('input[name="other_license"]:checked').val();
  const is_registered = $('input[name="is_registered"]:checked').val();

  // Define required fields based on income source
  const required_fields = {
    employment: ['employer_name', 'payroll_no', 'salary_bank', 'salary_account_name', 'salary_account_no', 'salary_account_branch', 'work_county', 'work_sub_county', 'employment_terms'],
    business: ['business_name', 'business_type', 'start_year', 'employees_no', 'business_town', 'business_location', 'business_owner', 'is_licensed', 'is_registered'],
    both: ['employer_name', 'payroll_no', 'salary_bank', 'salary_account_name', 'salary_account_no', 'salary_account_branch', 'work_county', 'work_sub_county', 'employment_terms', 'business_name', 'business_type', 'start_year', 'employees_no', 'business_town', 'business_location', 'business_owner', 'is_licensed', 'is_registered']
  };

  // Always optional fields
  const optional_fields = ['contract_expiry', 'director_details', 'partner_details', 'registration_date', 'certificate_number', 'other_license_details'];

  // Validate each field
  filtered_data.forEach((field) => {
    const input = $(`[name="${field.name}"]`);
    const error_txt = input.siblings('.error-txt');
    const is_required = required_fields[income_source] && required_fields[income_source].includes(field.name);
    const is_optional = optional_fields.includes(field.name);

    if (is_required && !is_optional && field.value.trim() === '') {
      input.addClass('input-error');
      error_txt.removeClass('hide').text('This field is required');
      has_errors = true;
    } else {
      input.removeClass('input-error');
      error_txt.addClass('hide');
    }
  });

  // Validate radio buttons
  if (!income_source) {
    $('#income-source-fieldset').addClass('input-error');
    has_errors = true;
  } else {
    $('#income-source-fieldset').removeClass('input-error');
  }

  if ((income_source === 'business' || income_source === 'both') && !business_owner) {
    $('#business-owner-fieldset').addClass('input-error');
    has_errors = true;
  } else {
    $('#business-owner-fieldset').removeClass('input-error');
  }

  if ((income_source === 'business' || income_source === 'both') && !is_licensed) {
    $('#licensed-fieldset').addClass('input-error');
    has_errors = true;
  } else {
    $('#licensed-fieldset').removeClass('input-error');
  }

  if ((income_source === 'business' || income_source === 'both') && !is_registered) {
    $('#registered-fieldset').addClass('input-error');
    has_errors = true;
  } else {
    $('#registered-fieldset').removeClass('input-error');
  }

  // Validate license fields if business is licensed
  if (is_licensed === '1') {
    const license_fields = ['expiry_date', 'license_number', 'license_agency'];
    license_fields.forEach(field => {
      const input = $(`#${field}`);
      const error_txt = input.siblings('.error-txt');
      if (!input.val().trim()) {
        input.addClass('input-error');
        error_txt.removeClass('hide').text('This field is required');
        has_errors = true;
      }
    });
  }

  // Validate other licenses if selected
  if (other_license === '1') {
    const firstLicenseType = $('input[name="license-type[]"]').first();
    const firstLicenseNumber = $('input[name="license-number[]"]').first();
    const firstExpiryDate = $('input[name="expiry-date[]"]').first();

    if (!firstLicenseType.val().trim() || !firstLicenseNumber.val().trim() || !firstExpiryDate.val().trim()) {
      [firstLicenseType, firstLicenseNumber, firstExpiryDate].forEach(input => {
        if (!input.val().trim()) {
          input.addClass('input-error');
          input.siblings('.error-txt').removeClass('hide').text('This field is required');
          has_errors = true;
        }
      });
    }
  }

  if (!has_errors) {
    // Prepare director details if it's a limited company
    const directorDetails = [];
    if (business_owner === 'limited') {
      const directorNames = $('input[name="director-name[]"]').map(function() { return $(this).val(); }).get();
      const directorIds = $('input[name="director-id[]"]').map(function() { return $(this).val(); }).get();
      const directorKraPins = $('input[name="director-kra-pin[]"]').map(function() { return $(this).val(); }).get();
      const directorAddresses = $('input[name="director-address[]"]').map(function() { return $(this).val(); }).get();
      const directorPhones = $('input[name="director-phone[]"]').map(function() { return $(this).val(); }).get();
      
      for (let i = 0; i < directorNames.length; i++) {
        if (directorNames[i] || directorIds[i] || directorKraPins[i] || directorAddresses[i] || directorPhones[i]) {
          directorDetails.push({
            name: directorNames[i],
            id: directorIds[i],
            kra_pin: directorKraPins[i],
            address: directorAddresses[i],
            phone: directorPhones[i]
          });
        }
      }
    }

    // Prepare partner details if it's a partnership
    const partnerDetails = [];
    if (business_owner === 'partnership') {
      const partnerNames = $('input[name="partner-name[]"]').map(function() { return $(this).val(); }).get();
      const partnerIds = $('input[name="partner-id[]"]').map(function() { return $(this).val(); }).get();
      const partnerKraPins = $('input[name="partner-kra-pin[]"]').map(function() { return $(this).val(); }).get();
      const partnerAddresses = $('input[name="partner-address[]"]').map(function() { return $(this).val(); }).get();
      const partnerPhones = $('input[name="partner-phone[]"]').map(function() { return $(this).val(); }).get();
      
      for (let i = 0; i < partnerNames.length; i++) {
        if (partnerNames[i] || partnerIds[i] || partnerKraPins[i] || partnerAddresses[i] || partnerPhones[i]) {
          partnerDetails.push({
            name: partnerNames[i],
            id: partnerIds[i],
            kra_pin: partnerKraPins[i],
            address: partnerAddresses[i],
            phone: partnerPhones[i]
          });
        }
      }
    }

    // Prepare other license details if selected
    const otherLicenseDetails = [];
    if (other_license === '1') {
      const licenseTypes = $('input[name="license-type[]"]').map(function() { return $(this).val(); }).get();
      const licenseNumbers = $('input[name="license-number[]"]').map(function() { return $(this).val(); }).get();
      const expiryDates = $('input[name="expiry-date[]"]').map(function() { return $(this).val(); }).get();
      
      for (let i = 0; i < licenseTypes.length; i++) {
        if (licenseTypes[i] || licenseNumbers[i] || expiryDates[i]) {
          otherLicenseDetails.push({
            type: licenseTypes[i],
            number: licenseNumbers[i],
            expiry_date: expiryDates[i]
          });
        }
      }
    }

    // Add all details to filtered_data
    if (business_owner === 'limited') {
      filtered_data.push({name: 'director_details', value: JSON.stringify(directorDetails)});
    }
    if (business_owner === 'partnership') {
      filtered_data.push({name: 'partner_details', value: JSON.stringify(partnerDetails)});
    }
    if (other_license === '1') {
      filtered_data.push({name: 'other_license_details', value: JSON.stringify(otherLicenseDetails)});
    }

    // Show loading state
    $(el).html('Saving...').prop('disabled', true).addClass('disabled');
    toggleSavingIndicatorOverlay();

    // First save the form data
    $.ajax({
      url: `/members/createnewindividual/${member_id}/step/4`,
      type: 'POST',
      data: filtered_data,
      success: (response) => {
        if (response.success) {
          // After successful data save, handle file uploads
          const formData = new FormData();
          
          // Partner files
          if (business_owner === 'partnership') {
            const partnerFiles = [
              'partner-passport-photo',
              'partner-id-front',
              'partner-id-back',
              'partner-kra-upload'
            ];
            
            partnerFiles.forEach(fieldName => {
              const fileInput = $(`#${fieldName}`)[0];
              if (fileInput && fileInput.files.length > 0) {
                if (fieldName.endsWith('[]')) {
                  Array.from(fileInput.files).forEach((file, index) => {
                    formData.append(`${fieldName}`, file);
                  });
                } else {
                  formData.append(fieldName, fileInput.files[0]);
                }
              }
            });

            // Partnership specific documents
            const partnershipDocs = $(`#partnership_deed_upload`)[0];
            const partnershipResolution = $(`#partnership_resolution_upload`)[0];
            
            if (partnershipDocs?.files[0]) {
              formData.append('partnership_deed_upload', partnershipDocs.files[0]);
            }
            if (partnershipResolution?.files[0]) {
              formData.append('partnership_resolution_upload', partnershipResolution.files[0]);
            }
          }

          // Director files
          if (business_owner === 'limited') {
            const directorFiles = [
              'director-passport-photo',
              'director-id-front',
              'director-id-back',
              'director-kra-upload'
            ];
            
            directorFiles.forEach(fieldName => {
              const fileInput = $(`#${fieldName}`)[0];
              if (fileInput && fileInput.files.length > 0) {
                if (fieldName.endsWith('[]')) {
                  Array.from(fileInput.files).forEach((file, index) => {
                    formData.append(`${fieldName}`, file);
                  });
                } else {
                  formData.append(fieldName, fileInput.files[0]);
                }
              }
            });

            // Company documents
            const companyDocs = [
              'cr12_upload',
              'company_kra_upload',
              'board_resolution_upload'
            ];
            
            companyDocs.forEach(fieldName => {
              const fileInput = $(`#${fieldName}`)[0];
              if (fileInput?.files[0]) {
                formData.append(fieldName, fileInput.files[0]);
              }
            });
          }

          // License files
          const licenseFiles = [
            'license_imgs',
            'license-upload'
          ];
          
          licenseFiles.forEach(fieldName => {
            const fileInput = $(`#${fieldName}`)[0];
            if (fileInput && fileInput.files.length > 0) {
              if (fieldName.endsWith('[]')) {
                Array.from(fileInput.files).forEach((file, index) => {
                  formData.append(`${fieldName}`, file);
                });
              } else {
                formData.append(fieldName, fileInput.files[0]);
              }
            }
          });

          // Check if there are any files to upload
          if (formData.has('partner-passport-photo') || 
              formData.has('director-passport-photo') || 
              formData.has('license_imgs') ||
              formData.has('license-upload[]')) {
            
            // Upload files
            $.ajax({
              url: `/members/createnewindividual/${member_id}/uploads/`,
              type: 'POST',
              data: formData,
              contentType: false,
              cache: false,
              processData: false,
              success: (uploadResponse) => {
                toggleSavingIndicatorOverlay();
                $(el).html('Save').prop('disabled', false).removeClass('disabled');
                
                if (uploadResponse.success) {
                  showNotification('success', response.message, 5);
                  window.location.hash = '#step-5';
                } else {
                  showNotification('error', uploadResponse.message);
                }
              },
              error: (error) => {
                toggleSavingIndicatorOverlay();
                $(el).html('Save').prop('disabled', false).removeClass('disabled');
                showNotification('error', error.responseJSON.error);
              }
            });
          } else {
            // No files to upload, proceed to next step
            toggleSavingIndicatorOverlay();
            $(el).html('Save').prop('disabled', false).removeClass('disabled');
            showNotification('success', response.message, 5);
            window.location.hash = '#step-5';
          }
        } else {
          toggleSavingIndicatorOverlay();
          $(el).html('Save').prop('disabled', false).removeClass('disabled');
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        toggleSavingIndicatorOverlay();
        $(el).html('Save').prop('disabled', false).removeClass('disabled');
        showNotification('error', error.responseJSON.error);
      }
    });
  }
};

// Add event listeners for the new fields
$(document).ready(function() {
  // Show/hide sections based on income source
  $('input[name="income_source"]').change(function() {
    const selectedValue = $(this).val();
    if (selectedValue === 'employment' || selectedValue === 'both') {
      $('#employment-details').show();
    } else {
      $('#employment-details').hide();
    }
    if (selectedValue === 'business' || selectedValue === 'both') {
      $('#business-details').show();
    } else {
      $('#business-details').hide();
    }
  });

  // Show/hide contract expiry field based on employment terms
  $('#employment_terms').change(function() {
    if ($(this).val() === 'contract') {
      $('#contract_expiry_field').show();
    } else {
      $('#contract_expiry_field').hide();
    }
  });

  // Show/hide business registration details based on business ownership and license status
  $('input[name="business_owner"], input[name="is_registered"], input[name="is_licensed"], input[name="other_license"]').change(function() {
    const ownershipValue = $('input[name="business_owner"]:checked').val();
    const isRegistered = $('input[name="is_registered"]:checked').val() === '1';
    const isLicensed = $('input[name="is_licensed"]:checked').val() === '1';
    const otherLicense = $('input[name="other_license"]:checked').val() === '1';

    if ((ownershipValue === 'owner' || ownershipValue === 'partnership' || ownershipValue === 'limited') && isRegistered) {
      $('#business-registration-details').show();
    } else {
      $('#business-registration-details').hide();
    }
    if ((ownershipValue === 'owner' || ownershipValue === 'partnership' || ownershipValue === 'limited') && isLicensed) {
      $('#business-license-details').show();
    } else {
      $('#business-license-details').hide();
    }
    if ((ownershipValue === 'owner' || ownershipValue === 'partnership' || ownershipValue === 'limited') && otherLicense) {
      $('#other-license-details').show();
    } else {
      $('#other-license-details').hide();
    }

    if (ownershipValue === 'limited') {
      $('#limited-company-details').show();
      $('#partnership-details').hide();
    } else if (ownershipValue === 'partnership') {
      $('#partnership-details').show();
      $('#limited-company-details').hide();
    } else {
      $('#limited-company-details').hide();
      $('#partnership-details').hide();
    }
  });

  // Trigger change events on page load to set initial state
  $('input[name="income_source"]:checked').trigger('change');
  $('#employment_terms').trigger('change');
  $('input[name="business_owner"]:checked').trigger('change');
  $('input[name="is_registered"]:checked').trigger('change');
  $('input[name="is_licensed"]:checked').trigger('change');
  $('input[name="other_license"]:checked').trigger('change');
});


/**
 * @method saveIndividualMemberUploadFiles
 * @param {Element} el - The element that triggered the event, in this case the button being clicked
 * @description saves the files uploaded by the user
 * @returns {void}
 */
const saveIndividualMemberUploadFiles = (el, member_id, page = null) => {
  const id_back = $('#id_back')[0];
  const id_front = $('#id_front')[0];
  const profile_pic = $('#profile_pic')[0];
  const client_sign_img = $('#client_sign_img')[0];
  // const guarantor_sign_img = $('#guarantor_sign_img')[0];
  // const garantor_agreement = $('#guarantor_agreement')[0];
  const client_agreement = $('#client_agreement')[0];
  const additional_documents1 = $('#additional_documents1')[0];
  const additional_documents2 = $('#additional_documents2')[0];

  const id_back_file = id_back ? id_back.files[0] : null;
  const id_front_file = id_front ? id_front.files[0] : null;
  const profile_pic_file = profile_pic ? profile_pic.files[0] : null;
  const client_sign_img_file = client_sign_img ? client_sign_img.files[0] : null;
  // const guarantor_sign_img_file = guarantor_sign_img ? guarantor_sign_img.files[0] : null;
  // const garantor_agreement_file = garantor_agreement ? garantor_agreement.files[0] : null;
  const client_agreement_file = client_agreement ? client_agreement.files[0] : null;
  const additional_documents1_file = additional_documents1 ? additional_documents1.files[0] : null;
  const additional_documents2_file = additional_documents2 ? additional_documents2.files[0] : null;
  // const reg_form_one = $('#reg_form_one')[0].files[0];
  // const reg_form_two = $('#reg_form_two')[0].files[0];
  // const reg_form_thr = $('#reg_form_thr')[0].files[0];
  // const reg_form_for = $('#reg_form_for')[0].files[0];
  // const reg_form_fiv = $('#reg_form_fiv')[0].files[0];
  // const reg_form_six = $('#reg_form_six')[0].files[0];
  // const reg_form_seven = $('#reg_form_seven')[0].files[0];
  // const reg_form_eight = $('#reg_form_eight')[0].files[0];
  // err
  let has_errors = false;
  // handle other to attach images and append important below
  const formData = new FormData();
  const initial_text = $(el).html();

  const images = [$('#id_back'), $('#id_front'), $('#profile_pic'), $('#client_sign_img'), $('#client_agreement')
    // $('#guarantor_sign_img'),
    //  $('#reg_form_one'), $('#reg_form_two'), $('#reg_form_thr'), $('#reg_form_for'), $('#reg_form_fiv'), $('#reg_form_six'), $('#reg_form_seven'), $('#reg_form_eight')
    // $('#guarantor_agreement'), 
    
  ];

  images.forEach((image) => {
    const img = $(image)[0] ? $(image)[0].files[0] : null;
    $(image).removeClass('input-error');
    // if (img && img.size > 800000) {
    //   showNotification('error', 'Image size should not exceed 800Kb');
    //   image.addClass('input-error');
    //   has_errors = true;
    // }
    if (page === 'register' || page !== null) {
      if (img === undefined || img === null) {
        showNotification('error', 'Upload all files to continue');
        $(image).addClass('input-error');
        has_errors = true;
      }
    }
  });

  if (has_errors) {
    return;
  }
  
  formData.append('id_back', id_back_file);
  formData.append('id_front', id_front_file);
  formData.append('profile_pic', profile_pic_file);
  formData.append('client_sign_img', client_sign_img_file);
  // formData.append('guarantor_sign_img', guarantor_sign_img_file);
  // formData.append('guarantor_agreement', garantor_agreement_file);
  formData.append('client_agreement', client_agreement_file);
  if (additional_documents1_file) {
    formData.append('additional_documents1', additional_documents1_file);
  }
  if (additional_documents2_file) {
    formData.append('additional_documents2', additional_documents2_file);
  }
  // formData.append('reg_form_one', reg_form_one);
  // formData.append('reg_form_two', reg_form_two);
  // formData.append('reg_form_thr', reg_form_thr);
  // formData.append('reg_form_for', reg_form_for);
  // formData.append('reg_form_fiv', reg_form_fiv);
  // formData.append('reg_form_six', reg_form_six);
  // formData.append('reg_form_seven', reg_form_seven);
  // formData.append('reg_form_eight', reg_form_eight);

  $(el).html('Uploading files...').prop('disabled', true).addClass('disabled');
  toggleSavingIndicatorOverlay();

  $.ajax({
    url: `/members/createnewindividual/${member_id}/uploads/`,
    type: 'POST',
    data: formData,
    contentType: false,
    cache: false,
    processData: false,
    success: (response) => {
      toggleSavingIndicatorOverlay();

      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (response.success) {
        // Send registration notification SMS
        $.ajax({
          url: `/api/send-member-registration-notification/${response['payload']['id']}`,
          type: 'POST',
          success: (smsResponse) => {
            console.log('Registration SMS sent successfully');
          },
          error: (smsError) => {
            console.error('Failed to send registration SMS:', smsError);
            // Don't show error to user since the member creation was successful
          }
        });
        showNotification('success', response['message']);
        setTimeout(() => {
          window.location.href = `/members/individual/${response['payload']['id']}`
        }, 1000);
      } else {
        showNotification('error', response.message);
      }
    },
    error: (error) => {
      toggleSavingIndicatorOverlay();
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', error['responseJSON']['error']);
    }
  });
}

/**
 * @method checkRetireInput
 * @param {Element} el - The element that triggered the event, in this case the button being clicked
 * @description Validates whether the input of input is valid for member retiring
 * @returns {void}
 */
const checkRetireInput = (el) => {
  const member_id = $('#retire-member-form').find('input[name="client_id_no"]').val();
  const confirm_member_id = $(el).val().trim();

  if (confirm_member_id === '') {
    return;
  }

  if (member_id !== confirm_member_id) {
    $(el).addClass('input-error');
    const button = $('.btn-danger').first();
    if (!button.hasClass('disabled')) {
      $('.btn-danger').first().addClass('disabled');
    }
    return;
  }
  $('.btn-danger').first().removeClass('disabled');
  $(el).removeClass('input-error');
}

/**
 * @method retireMember
 * @description retiring of the member from the group
 * @param {Element} el The element being clicked. In this cas the button
 * @returns {void}
 */
const retireMember = (el) => {
  const member_id = $('#retire-member-form').find('input[name="client_id_no"]').val();
  const initial_text = $(el).html();

  if ($(el).hasClass('disabled')) {
    return;
  }

  const data = {
    member_id,
  }

  $(el).html('Retiring member...').prop('disabled', true).addClass('disabled');

  $.ajax({
    url: `/members/retire/${member_id}`,
    type: 'POST',
    data,
    success: (response) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (response.success) {
        showNotification('success', 'Member retired successfully');
        setTimeout(() => {
          window.location.href = `/members/profile`;
        }, 1000);
      } else {
        showNotification('error', response.message);
      }
    },
    error: (error) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', error['responseJSON']['error']);
    }
  });
}

/**
 * @method constructFields
 * @description Constructs in the results area
 * @param {Element} e - The element that triggered the event, in this case the one being clicked
 * @param {string} url - The url to fetch the data from
 * @param {Function} rowConstructHandler - The callback function to be called after
 * the constructed row is added to the DOM
 */
const constructFields = async (e, url, rowConstructHandler) => {
  const search_results_div = $(e).parent();
  const not_found_p = $(search_results_div).find('.no-result');
  const list_div = $(search_results_div).find('div.list');
  const tbody = $(list_div).find('table tbody');
  const data = await getData(url);


  if (data.length === 0) {
    handleNotFound(not_found_p, list_div);
  } else {
    const val = $(e).val();
    // if val in numeric search ids else search name
    if (val.match(/^\d+$/)) {
      const filtered_data = data.filter(d => d['id_no'].toString().includes(val));
      constructResultsRows(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
    } else {
      const filtered_data = data.filter(d => d.name.toLowerCase().includes(val.toLowerCase()));
      constructResultsRows(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
    }
  }
}

/**
 * @method handleFound
 * @description Handles the case when results are found. Disables not found paragraph
 * of the results div and shows table
 * @param {Element} not_found_p - The paragraph element to be shown
 * @param {Element} list_div - The div element to be hidden holds the table
 * @returns {void}
 */
const handleFound = (not_found_p, list_div) => {
  $(not_found_p).addClass('hide');
  $(list_div).removeClass('hide');
}

/**
 * @method handleNotFound
 * @description Handles the case when no results are found. Enables not found paragraph
 * in the results div and hides table
 * @param {Element} not_found_p - The paragraph element to be shown
 * @param {Element} list_div - The div element to be hidden holds the table
 * @returns {void}
 */
const handleNotFound = (not_found_p, list_div) => {
  $(not_found_p).removeClass('hide');
  $(list_div).addClass('hide');
}

/**
 * @method constructResultsRows
 * @description Handles the construction of the rows in the results table
 * @param {Element} not_found_p - The paragraph element to be shown
 * @param {Element} list_div - The div element to be hidden holds the table
 * @param {Element} tbody - The tbody element to be appended to
 * @param {Array} data - The data to be appended to the table
 * @param {Function} rowConstructHandler - The method to be called when the constructed row is clicked
 * @param {Array} all_data - All the data of members
 * @returns {void}
 */
const constructResultsRows = (not_found_p, list_div, tbody,
  data, rowConstructHandler, all_data) => {
  if (data.length === 0) {
    handleNotFound(not_found_p, list_div);
    return;
  }
  handleFound(not_found_p, list_div);
  $(tbody).empty();
  data.slice(0, 10).forEach((member) => {
    const row = `
           <tr data-href="/members/${member.id}" onclick="clickableRow(this);">
               <td><p>${capitalize(member.name)}</p></td>
               <td>${member.phone}</td>
               <td>${member.id_no}</td>
               <td>${capitalize(member.town)}</td>
               <td>${capitalize(member.village)}</td>
           </tr>`;
    $(tbody).append(row);
    //    attach event to row
    $(tbody).find('tr:last-child').click(() => rowConstructHandler(member, all_data));
  });
}

/**
 * @method deleteMembershipProposal
 * @description Deletes a group membership proposal
 * @param {Element} el - The element that triggered the event, in this case the one being clicked
 * @param {String} member_id - The id of the member
 * @returns {void}
 */
const deleteMembershipProposal = (el, member_id) => {
  const initial_text = $(el).html();
  $(el).html('Deleting ...').prop('disabled', true).addClass('disabled');

  $.ajax({
    url: `/members/new/${member_id}`,
    type: 'DELETE',
    success: (response) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      if (response.success) {
        showNotification('success', response['message']);
        setTimeout(() => {
          window.history.back();
        }, 1000);
      } else {
        showNotification('error', response.message);
      }
    },
    error: (error) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', error['responseJSON']['error']);
    }
  });
}

/**
 * @method toggleClosingMemberExit
 * @description Toggles the closing member exit sections
 * @returns {void}
 */
const toggleClosingMemberExit = () => {
  $('.member-exit-summary-drawer').toggleClass('hidden');
}

/**
 * @method toggleProcessRequestOverlay
 * @description Toggles the process request overlay that shows processing request
 * @returns {void}
 */
const toggleProcessRequestOverlay = () => {
  $('#process-request-overlay').toggleClass('hide');
}

/**
 * @method collectCollateral
 * @description process group members collecting cash collateral
 * @param {Element} el - The element that triggered the event, in this case the one being clicked
 * @param {string} member_id - The id of the member
 */
const collectCollateral = (el, member_id) => {
  const form = $('#collect-collateral-form');
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).html('Withdrawing ...').prop('disabled', true).addClass('disabled');

    $.ajax({
      url: `/api/collateral/collect/members/${member_id}`,
      type: 'POST',
      data: data,
      success: (response) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        if (response.success) {
          showNotification('success', response['message']);
          setTimeout(() => {
            window.location.reload();
          }, 1000);
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

/**
 * @method offsetCashCollateral
 * @description make loan repayment with cash collateral
 * @param {Element} el - The element that triggered the event, in this case the one being clicked
 * @param {string} member_id - The id of the member
 * @returns {void}
 */
const offsetCashCollateral = (el, member_id) => {
  const checkConfirm = confirm('Are you sure you want to offset this member\'s loan with cash collateral? After operation member will exit group if collateral balance is KES 0');

  if (checkConfirm) {
    const initial_text = $(el).html();
    $(el).html('Saving ...').prop('disabled', true).addClass('disabled');
    toggleProcessRequestOverlay();

    // Proceed with offsetting
    $.ajax({
      url: `/api/collateral/offset/members/${member_id}`,
      type: 'POST',
      success: (response) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        toggleProcessRequestOverlay();
        if (response.success) {
          showNotification('success', response['message']);
          toggleClosingMemberExit();
          setTimeout(() => {
            window.location.reload();
          }, 2000);
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        toggleProcessRequestOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

/**
 * @method withdrawCashCollateral
 * @description process withdrawal of cash collateral from member to be collected later
 * @param {Element} el - The element that triggered the event, in this case the one being clicked
 * @param {string} member_id - The id of the member
 * @returns {void}
 */
const withdrawCashCollateral = (el, member_id) => {
  const withdrawalConfirm = confirm('Are you sure you want to withdraw cash collateral from this member? After operation member will exit group if collateral balance is KES 0');

  if (withdrawalConfirm) {
    const initial_text = $(el).html();
    $(el).html('Withdrawing ...').prop('disabled', true).addClass('disabled');
    toggleProcessRequestOverlay();

    // Proceed with withdrawal
    $.ajax({
      url: `/api/collateral/withdraw/members/${member_id}`,
      type: 'POST',
      success: (response) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        toggleProcessRequestOverlay();
        if (response.success) {
          showNotification('success', response['message']);
          toggleClosingMemberExit();
          setTimeout(() => {
            window.location.reload();
          }, 1000);
        } else {
          showNotification('error', response.message);
        }
      },
      error: (error) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        toggleProcessRequestOverlay();
        showNotification('error', error['responseJSON']['error']);
      }
    });
  }
}

/**
 * @method memberGroupExit
 * @param {Element} el - The element processing member exit
 * @param {*} member_id 
 */
const memberGroupExit = (el, member_id) => {
  const memberExitConfirm = confirm('Are you sure you want to retire this member.');

  if (memberExitConfirm) {
    const url = `/api/members/${member_id}/retire`;
    const initial_text = $(el).html();
    $(el).text('Exitting...').prop('disabled', true).addClass('disabled');

    sendRequest(url, {}, 'POST').then((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('success', message, 10);
      setTimeout(() => {
        window.location.reload();
      }, 2000);
    }).catch((err) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', err, 30);
    });
  }
}

const toggleMemberActionsOverlay = (overlayID) => {
  $(`#${overlayID}`).toggleClass('hidden');
}

/**
 * @method setCreditLimit
 * @description handles sending request to the server to change the credit limit of a member
 * @param {Element} el - The element being clicked to process the request
 * @param {String} member_id The ID of the member to change the limit
 * @returns {void}
 */
const setCreditLimit = (el, member_id) => {
  const form = $('#process-credit-limit');
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('Setting limit ...').prop('disabled', true).addClass('disabled');

    const url = `/api/members/${member_id}/limit`
    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      setTimeout(() => window.location.reload(), 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', message, 10);
    });
  }
}

/**
 * @method issueCredit
 * @description issues credit to a user
 * @param {Element} el 
 * @param {String} member_id 
 */
const issueCredit = (el, member_id) => {
  const form = $('#issue-credit-form');
  const data = form.serializeArray();
  
  // Add client-side validation
  const amount = parseFloat(form.find('input[name="amount"]').val());
  const category = form.find('select[name="issue_credit_category"]').val();
  const loanId = form.find('input[name="loan_id"]').val();

  if (!amount || isNaN(amount) || amount <= 0) {
    showNotification('error', 'Please enter a valid amount', 10);
    return;
  }

  if (!category) {
    showNotification('error', 'Please select a credit category', 10);
    return;
  }

  if (!loanId) {
    showNotification('error', 'Loan ID is required', 10);
    return;
  }

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('Issuing credit ...').prop('disabled', true).addClass('disabled');

    const url = `/api/loans/${member_id}/issue_credit`
    sendRequest(url, data, 'POST')
      .then((message) => {
        showNotification('success', message, 10);
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        setTimeout(() => window.location.reload(), 1000);
      })
      .catch((message) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        showNotification('error', message, 10);
      });
  }
}

/**
 * @method issueDebit
 * @description issues debit to a user
 * @param {Element} el 
 * @param {String} member_id 
 */
const issueDebit = (el, member_id) => {
  const form = $('#issue-debit-form');
  const data = form.serializeArray();
  console.log('Form data:', data);

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('Issuing debit ...').prop('disabled', true).addClass('disabled');

    const url = `/api/loans/${member_id}/issue_debit`
    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      setTimeout(() => window.location.reload(), 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', message, 10);
    });
  }
}

const issueDemandLetter = (el, member_id) => {
  const form = $('#issue-demand-letter-form');
  const formArray = form.serializeArray();
  const data = formArray;
  
  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('Generating demand letter ...').prop('disabled', true).addClass('disabled');

    const url = `/api/members/${member_id}/issue_demand_letter`;
    
    fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(Object.fromEntries(formArray.map(item => [item.name, item.value])))
    })
    .then(response => response.blob())
    .then(blob => {
      // Create a URL for the blob
      const url = window.URL.createObjectURL(blob);
      
      // Create a temporary anchor element and trigger download
      const a = document.createElement('a');
      a.style.display = 'none';
      a.href = url;
      a.download = 'demand_letter.pdf';
      document.body.appendChild(a);
      a.click();
      
      // Cleanup
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);

      showNotification('success', 'Demand letter has been generated and downloaded.', 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      toggleMemberActionsOverlay('issue-demand-letter');
    })
    .catch((error) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', error.message, 10);
    });
  }
}

/**
 * @method handleRepossessionAction
 * @description Handles the selection of repossession actions
 * @param {string} action 
 */
const handleRepossessionAction = (action) => {
    const activeLoanId = document.querySelector('[data-active-loan-id]')?.getAttribute('data-active-loan-id');
    
    if (!activeLoanId && action !== 'call-center') {
        showNotification('error', 'No active loan found', 5);
        return;
    }

    toggleMemberActionsOverlay('repossession-modal');
    
    if (action === 'call-center') {
        toggleMemberActionsOverlay('notes-modal');
    } else if (action === 'demand-letter') {
        const modal = document.getElementById('issue-demand-letter');
        modal.setAttribute('data-loan-id', activeLoanId);
        toggleMemberActionsOverlay('issue-demand-letter');
    } else if (action === 'repossess-assets') {
        const modal = document.getElementById('repossess-assets-modal');
        modal.setAttribute('data-loan-id', activeLoanId);
        toggleMemberActionsOverlay('repossess-assets-modal');
    }
}




const saveNotes = (el, member_id) => {
  const notesTextarea = document.getElementById('client-notes');
  const notes = notesTextarea.value.trim();
  const data = { notes: notes };  // Changed to object format
  console.log('Notes data:', data);

  if (notes && notes !== '-- Enter the notes --') {
    const initial_text = $(el).html();
    $(el).text('Saving notes...').prop('disabled', true).addClass('disabled');

    const url = `/api/members/${member_id}/notes`;
    sendRequest(url, data, 'POST').then((response) => {
      if (response.success) {
        showNotification('success', response.message, 10);
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        toggleMemberActionsOverlay('notes-modal');
        notesTextarea.value = '-- Enter the notes --';
        setTimeout(() => window.location.reload(), 10);
      } else {
        throw new Error(response.error || 'Notes Saved');
      }
    }).catch((error) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', error.message, 10);
    });
  } else {
    showNotification('error', 'Please enter valid notes before saving.', 10);
  }
  window.location.reload()
}


const deleteNote = (el, member_id, note_index) => {
  console.log(`Deleting note at index ${note_index} for member ${member_id}`);

  const initial_text = $(el).html();
  $(el).text('Deleting...').prop('disabled', true).addClass('disabled');

  const url = `/api/members/${member_id}/notes/${note_index}`;
  sendRequest(url, {}, 'DELETE').then((response) => {
    if (response.success) {
      showNotification('success', response.message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      // Remove the deleted note from the DOM
      $(el).closest('.note-entry').remove();
      setTimeout(() => window.location.reload(), 10);
    } else {
      throw new Error(response.error || 'Failed to delete note');
    }
  }).catch((error) => {
    $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
    showNotification('error', error.message, 10);
  });
}

/**
 * @method saveRepossessedAssets
 * @description Saves the repossessed assets to the database
 */
const saveRepossessedAssets = (member_id) => {
    console.log('saveRepossessedAssets called with member_id:', member_id);
    
    // Check if member_id is coming from hidden input if direct param is undefined
    if (!member_id) {
        const hiddenMemberId = document.querySelector('input[name="member_id"]')?.value;
        console.log('Trying to get member_id from hidden input:', hiddenMemberId);
        member_id = hiddenMemberId;
    }

    // Get loan ID
    const modal = document.getElementById('repossess-assets-modal');
    const loanId = modal.getAttribute('data-loan-id');
    console.log('Loan ID from modal:', loanId);

    // Validate loan ID is numeric
    if (!loanId || isNaN(parseInt(loanId))) {
        console.error('Invalid loan ID:', loanId);
        showNotification('error', 'Invalid loan ID', 5);
        return;
    }

    if (!loanId) {
        console.error('No loan ID found');
        showNotification('error', 'Loan ID not found', 5);
        return;
    }

    // Get existing assets status changes
    const existingAssetStatuses = document.getElementsByName('asset-status[]');
    console.log('Number of existing assets found:', existingAssetStatuses.length);
    
    const existingAssetIds = Array.from(existingAssetStatuses).map(select => select.getAttribute('data-asset-id'));
    const existingAssetCurrentConditions = document.getElementsByName('current-condition[]');
    const existingAssetCurrentValues = document.getElementsByName('current-value[]');
    
    console.log('Existing asset IDs:', existingAssetIds);

    const updatedExistingAssets = [];
    
    existingAssetStatuses.forEach((select, index) => {
        if (select.value === 'repossessed') {
            updatedExistingAssets.push({
                id: existingAssetIds[index],
                status: {
                    repossessed: true,
                    current_condition: existingAssetCurrentConditions[index].value,
                    current_value: parseFloat(existingAssetCurrentValues[index].value),
                    repossession_date: new Date().toISOString(),
                }
            });
        }
    });

    // Get new assets
    const newAssetRows = document.getElementById('new-assets-table').getElementsByTagName('tr');
    const newAssets = [];
    
    Array.from(newAssetRows).forEach(row => {
        const inputs = row.getElementsByTagName('input');
        const selects = row.getElementsByTagName('select');
        
        if (inputs.length && selects.length) {
            const name = inputs[0].value.trim();
            const brand = inputs[1].value.trim();
            const value = parseFloat(inputs[2].value);
            const description = inputs[3].value.trim();
            const condition = selects[0].value;

            if (name && brand && condition && value && description) {
                newAssets.push({
                    name,
                    brand,
                    condition,
                    value,
                    description,
                    status: {
                        repossessed: true,
                        current_condition: condition,
                        current_value: value,
                        repossession_date: new Date().toISOString(),
                    }
                });
            }
        }
    });

    const finalPayload = {
        existing_assets: updatedExistingAssets,
        new_assets: newAssets,
        member_id: member_id,
        loan_id: parseInt(loanId), // Convert to integer
        notes: document.getElementById('repossession-notes').value.trim()
    };

    console.log('Final payload being sent:', finalPayload);

    fetch(`/api/members/${member_id}/save_repossessed_assets`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(finalPayload)
    })
    .then(response => {
        console.log('Response status:', response.status);
        if (!response.ok) {
            return response.json().then(data => {
                throw new Error(data.error || 'Failed to save assets');
            });
        }
        return response.json();
    })
    .then(data => {
        console.log('Response data:', data);
        if (data.message) {
            showNotification('success', data.message, 10);
            toggleMemberActionsOverlay('repossess-assets-modal');
            setTimeout(() => window.location.reload(), 1000);
        }
    })
    .catch(error => {
        console.error('Error:', error);
        showNotification('error', error.message, 10);
    });
}
// ##################Ali re assesment#####################
document.addEventListener('DOMContentLoaded', function() {
  const form = document.getElementById('business-reassessment-form');
  const assessedBySelect = document.getElementById('assessed-by');
  const otherAssessorField = document.getElementById('other-assessor-field');

  // Function to handle the 'assessed by' select change
  function handleAssessedByChange() {
    if (assessedBySelect.value === 'other') {
      otherAssessorField.style.display = 'block';
    } else {
      otherAssessorField.style.display = 'none';
    }
  }

  // Set up event listener for 'assessed by' select
  if (assessedBySelect) {
    assessedBySelect.addEventListener('change', handleAssessedByChange);
  }

  // Set current date
  const reassessmentDateInput = document.getElementById('reassessment-date');
  if (reassessmentDateInput) {
    reassessmentDateInput.valueAsDate = new Date();
  }

  // Form submission handling
  if (form) {
    form.addEventListener('submit', function(e) {
      e.preventDefault();
      
      const formData = new FormData(form);
      const jsonData = {};
      formData.forEach((value, key) => {
        jsonData[key] = value;
      });
      
      fetch(form.action, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(jsonData)
      })
      .then(response => {
        if (!response.ok) {
          throw new Error('Network response was not ok');
        }
        return response.json();
      })
      .then(data => {
        if (data.success) {
          alert('Reassessment submitted successfully');
          // Redirect or perform other actions on success
          // window.location.href = `/members/individual/${jsonData.member_id}`;
            window.location.href = `/members/individual/${memberId}/reassess`;
        } else {
          alert('Error: ' + (data.message || 'Unknown error occurred'));
        }
      })
      .catch(error => {
        console.error('Error:', error);
        alert('An error occurred while submitting the reassessment: ' + error.message);
      });
    });
  }
});
function openReassessmentForm(memberId) {
  window.location.href = `/members/individual/${memberId}/reassess`;
}
// ###################################################

function addNewAssetRow() {
  const tbody = document.getElementById('new-assets-table');
  const newRow = document.createElement('tr');
  
  newRow.innerHTML = `
      <td>
          <input type="text" class="form-control" name="new-asset-name[]" placeholder="Asset name" required>
      </td>
      <td>
          <input type="text" class="form-control" name="new-asset-brand[]" placeholder="Brand" required>
      </td>
      <td>
          <select class="form-control" name="new-asset-condition[]" required>
              <option value="">Select condition</option>
              <option value="excellent">Excellent</option>
              <option value="good">Good</option>
              <option value="fair">Fair</option>
              <option value="poor">Poor</option>
          </select>
      </td>
      <td>
          <input type="number" class="form-control" name="new-asset-value[]" placeholder="Value" required>
      </td>
      <td>
          <input type="text" class="form-control" name="new-asset-description[]" placeholder="Description" required>
      </td>
      <td>
          <button type="button" class="btn-danger" onclick="removeAssetRow(this)">
              <i class="fi fi-rs-trash"></i>
          </button>
      </td>
  `;
  
  tbody.appendChild(newRow);
}

function removeAssetRow(button) {
  button.closest('tr').remove();
}
/**
 * @method bmApproval
 * @description approve individual member bm func
 * @param {Element} el 
 * @param {String} member_id 
 */
const bmApproval = (el, member_id) => {
  const form = $('#bm_approval_form');
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('BM approving ...').prop('disabled', true).addClass('disabled');

    const url = `/api/members/${member_id}/bmapproval`
    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      setTimeout(() => window.location.reload(), 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', message, 10);
    });
  }
}

/**
 * @method hqApproval
 * @description approve individual member hq func
 * @param {Element} el 
 * @param {String} member_id 
 */
const hqApproval = (el, member_id) => {
  const form = $('#hq_approval_form');
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('HQ approving ...').prop('disabled', true).addClass('disabled');

    const url = `/api/members/${member_id}/hqapproval`
    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      setTimeout(() => window.location.reload(), 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', message, 10);
    });
  }
}

// decline approval bar

/**
 * @method toggleDeclineMemberApproval
 * @description Toggles decline approval bar
 * @returns {void}
 */
const toggleDeclineMemberApproval = (section = null) => {
  if (section === 'show') {
    $('.decline-member-approval').show();
  } else {
    $('.decline-member-approval').hide();
  }
}

/**
 * @method declineApproval
 * @description approve individual member hq func
 * @param {Element} el 
 * @param {String} member_id 
 */
const declineApproval = (el, current_form, member_id) => {
  const form = $(`#${current_form}`);
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('Declining approval ...').prop('disabled-two', true).addClass('disabled-two');

    const url = `/api/members/${member_id}/declineapproval`
    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled-two', false).removeClass('disabled-two');
      setTimeout(() => window.location.reload(), 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled-two', false).removeClass('disabled-two');
      showNotification('error', message, 10);
    });
  }
}

/**
 * @method devdeclineApproval
 * @description decline approval for individual member (developer version)
 * @param {Element} el 
 * @param {String} member_id 
 */
const devdeclineApproval = (el, member_id) => {
  const initial_text = $(el).html();
  $(el).text('Declining approval ...').prop('disabled-two', true).addClass('disabled-two');

  // Get user ID from button's data attribute
  const userId = $(el).data('user-id');
  
  // Create data array with approval ID
  const data = [{
    name: 'bm_approval_id',
    value: userId
  }];

  const url = `/api/members/${member_id}/declineapproval`
  sendRequest(url, data, 'POST').then((message) => {
    showNotification('success', message, 10);
    $(el).html(initial_text).prop('disabled-two', false).removeClass('disabled-two');
    setTimeout(() => window.location.reload(), 1000);
  }).catch((message) => {
    $(el).html(initial_text).prop('disabled-two', false).removeClass('disabled-two');
    showNotification('error', message, 10);
  });
}

/**
 * @method restoreMember
 * @description restore individual member
 * @param {Element} el 
 * @param {String} member_id 
 */
const restoreMember = (el, member_id) => {
  const form = $('#restore_member_form');
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('Restoring member ...').prop('disabled', true).addClass('disabled');

    const url = `/api/members/${member_id}/restoremember`
    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      setTimeout(() => window.location.reload(), 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', message, 10);
    });
  }
}

/**
 * @method deleteIndividualMember
 * @description restore individual member
 * @param {Element} el 
 * @param {String} member_id 
 */
const deleteIndividualMember = (el, member_id) => {
  const initial_text = $(el).html();
  $(el).text('Deleting member ...').prop('disabled', true).addClass('disabled');

  const url = `/api/members/${member_id}/deleteindividualmember`
  data = [
    {
      name: 'member_id',
      value: member_id
    }
  ]
  sendRequest(url, data, 'POST').then((message) => {
    showNotification('success', message, 10);
    $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
    // setTimeout(() => window.location.reload(), 1000);
    window.location.href = "/members/individual/individual-profile";
  }).catch((message) => {
    $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
    showNotification('error', message, 10);
  });
}

/**
 * @method devdeleteIndividualMember
 * @description restore individual member
 * @param {Element} el 
 * @param {String} member_id 
 */
const devdeleteIndividualMember = (el, member_id) => {
  const initial_text = $(el).html();
  $(el).text('Deleting member ...').prop('disabled', true).addClass('disabled');

  const url = `/api/members/${member_id}/devdeleteindividualmember`
  data = [
    {
      name: 'member_id',
      value: member_id
    }
  ]
  sendRequest(url, data, 'POST').then((message) => {
    showNotification('success', message, 10);
    $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
    // setTimeout(() => window.location.reload(), 1000);
    window.location.href = "/members/individual/individual-profile";
  }).catch((message) => {
    $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
    showNotification('error', message, 10);
  });
}

function addNewDirectorRow() {
  const container = document.getElementById('directors-container');
  const newRow = container.querySelector('.director-details-row').cloneNode(true);
  const rowCount = container.querySelectorAll('.director-details-row').length;
  const newIndex = rowCount + 1;
  
  // Clear input values
  newRow.querySelectorAll('input').forEach(input => {
      input.value = '';
      
      // Handle file inputs
      if (input.type === 'file') {
          const inputId = input.id;
          const baseId = inputId.replace(/_\d+$/, ''); // Remove any existing number
          const newId = `${baseId}_${newIndex}`;
          
          // Update input ID
          input.id = newId;
          
          // Update label's for attribute
          const label = input.closest('.field').querySelector('label');
          if (label) {
              label.setAttribute('for', newId);
          }
          
          // Update file-custom span onclick
          const fileCustom = input.parentElement.querySelector('.file-custom');
          if (fileCustom) {
              fileCustom.setAttribute('onclick', `showImageSourceDialog(event, '${newId}')`);
          }
          
          // Clear any existing preview
          const previewDiv = input.closest('.field').querySelector('.image-preview');
          if (previewDiv) {
              previewDiv.innerHTML = '';
          }
      }
  });
  
  // Add delete functionality
  newRow.querySelector('.delete-entry').addEventListener('click', function() {
      this.closest('.director-details-row').remove();
  });
  
  container.appendChild(newRow);
}

// Add delete functionality to the initial row
document.querySelector('.delete-entry').addEventListener('click', function() {
  if (document.querySelectorAll('.director-details-row').length > 1) {
    this.closest('.director-details-row').remove();
  }
});

function addNewPartnerRow() {
  const container = document.getElementById('partners-container');
  const newRow = container.querySelector('.partner-details-row').cloneNode(true);
  const rowCount = container.querySelectorAll('.partner-details-row').length;
  const newIndex = rowCount + 1;
  
  // Clear input values
  newRow.querySelectorAll('input').forEach(input => {
    input.value = '';
    
    // Handle file inputs
    if (input.type === 'file') {
      const inputId = input.id;
      const baseId = inputId.replace(/_\d+$/, ''); // Remove any existing number
      const newId = `${baseId}_${newIndex}`;
      
      // Update input ID
      input.id = newId;
      
      // Update label's for attribute
      const label = input.closest('.field').querySelector('label');
      if (label) {
        label.setAttribute('for', newId);
      }
      
      // Update file-custom span onclick
      const fileCustom = input.parentElement.querySelector('.file-custom');
      if (fileCustom) {
        fileCustom.setAttribute('onclick', `showImageSourceDialog(event, '${newId}')`);
      }
      
      // Clear any existing preview
      const previewDiv = input.closest('.field').querySelector('.image-preview');
      if (previewDiv) {
        previewDiv.innerHTML = '';
      }
    }
  });
  
  // Add delete functionality
  newRow.querySelector('.delete-entry').addEventListener('click', function() {
    this.closest('.partner-details-row').remove();
  });
  
  container.appendChild(newRow);
}

// Add delete functionality to the initial row
document.querySelector('.delete-entry').addEventListener('click', function() {
  if (document.querySelectorAll('.partner-details-row').length > 1) {
    this.closest('.partner-details-row').remove();
  }
});

const addNewLicenseRow = () => {
  const container = $('#licenses-container');
  const newRow = container.children().first().clone();
  const rowCount = container.children().length;
  const newIndex = rowCount + 1;
  
  // Clear all input values
  newRow.find('input').val('');
  newRow.find('.image-preview').empty();
  newRow.find('.error-txt').addClass('hide').text('');
  newRow.find('.input-error').removeClass('input-error');
  
  // Update file input IDs and related elements
  const fileInput = newRow.find('input[type="file"]');
  const baseId = 'license-upload';
  const newId = `${baseId}_${newIndex}`;
  
  fileInput.attr('id', newId);
  newRow.find('label[for^="license-upload"]').attr('for', newId);
  newRow.find('.file-custom').attr('onclick', `showImageSourceDialog(event, '${newId}')`);
  
  // Add delete functionality
  newRow.find('.delete-entry').click(function() {
      $(this).closest('.license-details-row').remove();
  });
  
  container.append(newRow);
};

// Add delete functionality to the first row
$(document).ready(function() {
  $('.license-details-row .delete-entry').click(function() {
    const totalRows = $('.license-details-row').length;
    if (totalRows > 1) {
      $(this).closest('.license-details-row').remove();
    }
  });
});

/**
 * @method saveNormalNotes
 * @description Saves the normal notes
 * @returns {void}
 */
function saveNormalNotes() {
  const data = {
    notes: document.getElementById('normal-notes').value
  }
  const member_id = document.getElementById('member_id').value;
  const url = `/api/members/${member_id}/notes`;
  sendRequest(url, data, 'POST').then((message) => {
    showNotification('success', message, 10);
    toggleMemberActionsOverlay('normal-notes-modal');
    window.location.reload();
  }).catch((message) => {
    showNotification('error', message, 10);
  });
}

