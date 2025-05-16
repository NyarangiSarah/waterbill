// /**
//  * @method getAllocationsData
//  * @description Gets the allocations data from the DOM
//  * @returns {Object} The allocations data
//  */
// const getAllocationsData = () => {
//   const collections_div = $('#members-collections-data');
//   const tbody = $(collections_div).find('table tbody');
//   const rows = $(tbody).find('tr');
//   const data = [];
//   let isValid = true;

//   // find all inputs and select and validate
//   $(tbody).find('input, select').each((index, input) => {
//     const val = $(input).val().trim();
//     $(input).removeClass('input-error');
//     if (val === '') {
//       isValid = false;
//       $(input).addClass('input-error');
//     }
//   });

//   if (isValid) {
//     rows.each((index, row) => {
//       const id_no = $(row).data('id_no');
//       const type = $(row).find('select[name="type"]').val();
//       const amount = $(row).find('input[name="amount"]').val();
//       if (type && amount) {
//         data.push({
//           id_no,
//           type,
//           amount,
//           meeting_id
//         });
//       }
//     });

//     return data
//   } else {
//     showNotification('error', 'Please fill in all fields');
//     return false;
//   }
// }

// const meeting_id = $('#meeting_id').val();
// const group_id = $('#group_id').val();

// /**
//  * @method saveAllocationsData
//  * @param {Element} el - The element that triggered the event, in this case button being clicked
//  * @description Sends the allocations data to the server to be saved in database
//  * @returns {void}
//  */
// const saveAllocationsData = (el) => {
//   const allocationsData = getAllocationsData();
//   const initial_text = $(el).html();

//   const data = {
//     allocations: allocationsData,
//     group_id,
//     meeting_id,
//   }

//   if (allocationsData !== false) {
//     $(el).text('Saving information...').prop('disabled', true).addClass('disabled');
//     $.ajax({
//       url: '/api/allocations',
//       type: 'POST',
//       data: JSON.stringify(data),
//       contentType: 'application/json',
//       success: (data) => {
//         $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
//         if (data.success) {
//           showNotification('success', 'Allocations saved successfully');
//           setTimeout(() => {
//             window.location.reload();
//           }, 1000);
//         } else {
//           showNotification('error', data.message);
//         }
//       },
//       error: (err) => {
//         $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
//         showNotification('error', err['responseJSON']['error']);
//       }
//     });
//   }
// }


// /**
//  * @method constructApprovedLoansHtml
//  * @description Handles the construction of the approved loans table in the minutes page
//  * @param {Object} member - The data of the current member constructing row for
//  * @param {Array} all_members - All the data of members
//  * @returns {void}
//  */
// const constructApprovedLoansHtml = (member, all_members) => {
//   const list_div = $('#create_approved_loans');
//   if (list_div.hasClass('hide')) {
//     list_div.removeClass('hide');
//     $('#create_approved_loans_not_found').addClass('hide');
//   }

//   const tbody = $(list_div).find('tbody');
//   // find child with data id as member.id_no
//   const child = $(tbody).find(`tr[data-id="${member.id_no}"]`)[0];
//   if (child) {
//     return;
//   }
//   let memberOptions = '';
//   all_members.forEach((other_member) => {
//     if (other_member.id_no !== member.id_no) {
//       memberOptions += `<option value="${other_member.id_no}">${other_member.name}</option>`;
//     }
//   });
//   const tr = `
//           <tr data-id="${member.id_no}" data-name="${member.name}">
//             <td class="name flex-row-left vert-hor-center" style="min-width: 200px;">
//               <div class="icon">
//                 <div class="outline"></div>
//                 <i class="fi fi-rs-man-head"></i>
//               </div>
//               <p>${capitalize(member.name)}</p>
//             </td>
//             <td><input type="checkbox" name="business_visited"></td>
//             <td><input type="number" name="amount"/></td>
//             <td>
//                 <select name="guarantor_1">
//                     <option value="">Select from members</option>
//                     ${memberOptions}
//                 </select>
//             </td>
//             <td>
//                 <select name="guarantor_2">
//                     <option value="">Select from members</option>
//                     ${memberOptions}
//                 </select>
//             </td>
//             <td>
//                 <select name="witness">
//                     <option value="">Select from members</option>
//                     ${memberOptions}
//                 </select>
//             </td>
//             <td class="action"><i class="fi fi-rs-cross-circle" onclick="removeEntry(this)"></i></td>
//           </tr>`;
//   $(tbody).append(tr);
// }

// /**
//  * @method removeEntry
//  * @description removes a member field from the tbody DOM element of table
//  * @param {Element} currentElement The element we are clicking. This is the cross icon
//  * @returns {void}
//  */
// const removeEntry = (currentElement) => {
//   const td = currentElement.parentNode;
//   const tr = td.parentNode;
//   const tbody = tr.parentNode;
//   tbody.removeChild(tr);
// }


// const loansData = []
// /**
//  * @method collectNewLoanData
//  * @description Collects the data from the new loan form
//  * @returns {Object} - The data collected from the form
//  */
// const collectNewLoansData = () => {
//   const tbody = $('#create_approved_loans').find('tbody');
//   let hasErrors = false;
//   $(tbody).find('tr td').each((index, td) => {
//     const input = $(td).find('input, select').first();
//     input.removeClass('input-error');
//     if (input && input.val() === '') {
//       input.addClass('input-error');
//       hasErrors = true;
//     }
//   })
//   loansData.length = 0;
//   $(tbody).find('tr').each((index, tr) => {
//     const id_no = $(tr).data('id');
//     const name = $(tr).data('name');
//     const business_visited = $(tr).find('td:nth-child(2) input').prop('checked');
//     const amount = $(tr).find('td:nth-child(3) input').val() || 0;
//     const guarantor_1 = $(tr).find('td:nth-child(4) select').val() || '';
//     const guarantor_2 = $(tr).find('td:nth-child(5) select').val() || '';
//     const witness = $(tr).find('td:nth-child(6) select').val() || '';

//     const loan_data = { id_no, name, business_visited, amount, guarantor_1, guarantor_2, witness };
//     loansData.push(loan_data);
//   });
//   return hasErrors;
// }

// /**
//  * @method submitLoansSectionData
//  * @param {Element} el - The element that triggered the event, in this case button being clicked
//  * @description Submits the loan data to the server to be saved in database
//  * @returns {void}
//  */
// const submitLoansSectionData = (el) => {
//   const input_errors = collectNewLoansData();
//   if (!input_errors) {
//     const data = {};
//     data.approved_loans = loansData;
//     data.meeting_id = meeting_id;
//     const initial_text = $(el).html();

//     $(el).html('Saving Information...').prop('disabled', true).addClass('disabled');
//     $.ajax({
//       url: '/api/loans/create',
//       type: 'POST',
//       data: JSON.stringify(data),
//       contentType: 'application/json',
//       success: (res) => {
//         $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
//         if (res.success) {
//           showNotification('success', 'Loans created successfully');
//         } else {
//           showNotification('error', res.message);
//         }
//         setTimeout(() => {
//           window.location.reload();
//         }, 1000);
//       },
//       error: (err) => {
//         $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
//         showNotification('error', err['responseJSON']['error']);
//       }
//     });
//   } else {
//     showNotification('error', 'Please fill in all the required fields');
//   }

// }


// const removeRowEntryStep2 = (el) => {
//   $(el).parent().parent().remove();
// }

// /**
//  * @method constructCollectionsElements
//  * @description Constructs the collections elements
//  * @param {Object} member - The member to be added to the collections
//  * @returns {void}
//  */
// const constructCollectionsElements = async (member) => {
//   const collections_div = $('#members-collections-data');
//   const not_found_collections_div = $('#not-found-collections-info');
//   const tbody = $(collections_div).find('table tbody');
//   // const allocation_types = await fetchAllocationTypes();


//   if (!not_found_collections_div.hasClass('hide')) {
//     not_found_collections_div.addClass('hide');
//     collections_div.removeClass('hide');
//   }

//   const row = `
//         <tr data-id_no=${member.id_no}>
//             <td class="name flex-row-left vert-hor-center" style="min-width: 200px;">
//               <div class="icon">
//                 <div class="outline"></div>
//                 <i class="fi fi-rs-man-head"></i>
//               </div>
//               <p>${capitalize(member.name)}</p>
//             </td>
//             <td>${member.phone}</td>
//             <td>
//               <select name="type" id="collection-type">
//                 <option value="">-- Select allocation --</option>
//                 ${memberAllocationOptions(member)}
//               </select>
//             </td>
//             <td>
//               <input type="number" name="amount" id="collection-amount">
//             </td>
//             <td class="action"><i class="fi fi-rs-cross-circle" onclick="removeEntry(this)"></i></td>
//         </tr>`;

//   $(tbody).append(row);
// }

// /**
//  * @method memberAllocationOptions
//  * @description Constructs the allocation select options for the member
//  * @param {Object} member - The member object with the member details
//  * @returns {String} - The html string of the options
//  */
// const memberAllocationOptions = (member) => {
//   let options = '';
//   for (const [key, value] of Object.entries(member.allocations_can_make)) {
//     options += `<option value="${value}">${key}</option>`;
//   }

//   return options
// }
