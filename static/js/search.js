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
      const filtered_data = data.filter(d => d['group']['id'].toString().includes(val));
      constructResultsRows(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
    } else {
      const filtered_data = data.filter(d => d['id'].includes(val));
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

const meeting_statuses = {
  0: 'Not Started',
  1: 'Pending start',
  2: 'In Progress',
  3: 'Ended',
  4: 'Cancelled',
  5: 'Missed'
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
  data.slice(0, 10).forEach((meeting) => {
    const row = `
           <tr data-href="/meetings/${meeting.id}" onclick="clickableRow(this);">
              <td>${meeting.id}</td>
              <td>${dateFromString(meeting.date)}</td>
              <td>${capitalize(meeting.venue)}</td>
              <td>${meeting_statuses[meeting.status]}</td>
              <td>${capitalize(meeting.group.name.split(' ').slice(0, 2).join(' '))}</td>
           </tr>`;
    $(tbody).append(row);
    // attach event to row
    // $(tbody).find('tr:last-child').click(() => rowConstructHandler(member, all_data));
  });
}
