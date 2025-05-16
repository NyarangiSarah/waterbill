/**
 * @method getName
 * @param {string} name
 * @description Returns the first two words of the name
 * @returns {string}
 */
const getName = (name) => {
  const names = name.split(' ');
  return capitalize(names.slice(0, 2).join(' '));
}

/**
 * @method toggleMemberActionsOverlay
 * @param {string} overlayID
 * @description Toggles the member actions overlay
 * @returns {void}
 */
const toggleMemberActionsOverlay = (overlayID) => {
  $(`#${overlayID}`).toggleClass('hidden');
  console.log(`#${overlayID}`);
  console.log(`#${overlayID} .hintBoxIndividualTxt`);
  // console.log
}


/**
 * @method roundTo
 * @param {string} n amount to round to
 *  * @param {string} digits times to round to
 * @description Returns rounded to values
 * @returns {string}
 */
const roundTo = (n, digits) => {
  var negative = false;
  if (digits === undefined) {
      digits = 0;
  }
  if (n < 0) {
      negative = true;
      n = n * -1;
  }
  var multiplicator = Math.pow(10, digits);
  n = parseFloat((n * multiplicator).toFixed(11));
  n = (Math.round(n) / multiplicator).toFixed(digits);
  if (negative) {
      n = (n * -1).toFixed(digits);
  }
  return n;
}

/**
 * @method RowHeader
 * @description Returns the header of the table
 * @returns {JSX}
 */
const IndividualMembersRowHeader = ({ onSelectAll, allSelected }) => {
  // Get permissions from the data attributes
  const rootElement = document.getElementById('all-individual-members-page');
  const isAdmin = rootElement.dataset.isAdmin === 'True';

  return (
    <div className="row-header allocations-cols flex-row-space-between vert-hor-center sticky" style={{ top: '52px' }}>
      {/* Only show checkbox if user has permission */}
      {isAdmin && (
        <div>
          <label style={{ fontSize: '11px' }}>
            <input 
              type="checkbox"
              checked={allSelected}
              onChange={onSelectAll}
            />
            Select All 
          </label>
        </div>
      )}
      <div>
        <p>Created On</p>
      </div>
      <div>
        <p>Name</p>
      </div>
      <div>
        <p>Phone</p>
      </div>
      <div>
        <p>Id No.</p>
      </div>
      <div>
        <p>Business Type</p>
      </div>
      <div>
        <p>County</p>
      </div>
      <div>
        <p>Branch</p>
      </div>
      <div>
        <p>Team</p>
      </div>
      <div>
        <p>Village</p>
      </div>
      <div>
        <p>Cash Collateral</p>
      </div>
      <div>
        <p>BM Approval</p>
      </div>
      <div>
        <p>HQ Approval</p>
      </div>
      <div>
        <p>Status</p>
      </div>
    </div>
  )
}

/**
 * @method Row
 * @param {object} loan
 * @description Returns the constructed row of the table
 * @returns {JSX}
 */
const IndividualMembersRow = ({ data, isSelected, onCheckboxChange }) => {
  const rootElement = document.getElementById('all-individual-members-page');
  const isAdmin = rootElement.dataset.isAdmin === 'True';

  // Add detailed logging
  // console.log('Member approval details:', {
  //   name: data.name,
  //   bm_approval: {
  //     value: data.im_bm_approval,
  //     type: typeof data.im_bm_approval,
  //     isNull: data.im_bm_approval === null,
  //     stringified: JSON.stringify(data.im_bm_approval)
  //   },
  //   hq_approval: {
  //     value: data.im_hq_approval,
  //     type: typeof data.im_hq_approval,
  //     isNull: data.im_hq_approval === null,
  //     stringified: JSON.stringify(data.im_hq_approval)
  //   }
  // });
  // Function to format the date as DD/MM/YYYY
  const formatDate = (dateString) => {
    const [year, month, day] = dateString.split('T')[0].split('-');
    return `${day}/${month}/${year}`;
  };

  return (
    <div className="row allocations-cols flex-row-space-between vert-hor-center">
      {isAdmin && (
        <div>
          <input 
            type="checkbox"
            checked={isSelected}
            onChange={onCheckboxChange}
          />
        </div>
      )}
      <div>
        {/* <p>{new Date(data.created_at).toISOString().slice(0, 10).split("-").reverse().join("/")}</p> */}
        <p>{formatDate(data.created_at)}</p>
      </div>
      <div>
        <p>{getName(data.name)}</p>
      </div>
      <div>
        <p><a href={`/members/individual/${data.id}`} style={{ color: 'var(--secondary-color)', textDecoration: 'underline dotted' }}>{data.phone}</a></p>
      </div>
      <div>
        <p>{data.id_no}</p>
      </div>
      <div>
        <p>{data.business_type}</p>
      </div>
      <div>
        <p>{data.county}</p>
      </div>
      <div>
        <p>{data.branch.name}</p>
      </div>
      <div>
        <p>{data.team}</p>
      </div>
      <div>
        <p>{data.village}</p>
      </div>
      <div>
        <p>{numberWithCommas(roundTo(data.cash_collateral, 2))}</p>
      </div>
      <div>
        <p className={(data.im_bm_approval === null) ? 'pending' : 'active'}>
          {(data.im_bm_approval === null) ? 'Pending' : 'Approved'}
        </p>
      </div>
      <div>
        <p className={(data.im_hq_approval === null) ? 'pending' : 'active'}>
          {(data.im_hq_approval === null) ? 'Pending' : 'Approved'}
        </p>
      </div>
      <div>
        <p className={(data.active_inactive_status === 'active') ? 'active' : (data.active_inactive_status === 'declined') ? 'rejected' : 'pending'}>
        {(data.im_bm_approval === null) ? 'Not BM Approved' 
        : (data.im_hq_approval === null) ? 'Not HQ Approved' 
        : ((data.active_inactive_status === 'active') ? 'Active' : (data.active_inactive_status === 'declined') ? 'Declined' : 'MF Not Paid')}
        </p>
      </div>
    </div>
  )
}

/**
 * @method RowFooter
 * @description Returns the footer of the table with total amounts
 * @returns {JSX}
 */
const RowFooter = ({ data, checkIfFiltered }) => {
  let total_cash_collateral = 0;
  const [totalCashCollateral, setTotalCashCollateral] = useState(0);

  if (checkIfFiltered === 'yes') {
    total_cash_collateral += data.reduce((acc, curr) => acc + curr.cash_collateral, 0);
  } else {
    const fetchCollateralTotal = async () => {
      let res = await fetchData('/api/members/individualtotalcashcollateral');
      if (res.success) {
        setTotalCashCollateral(res.data['payload']);
      }
    }
    useEffect(() => {
      (async () => {
        fetchCollateralTotal();
      })();
    }, []);
  }

  return (
    <div className="row-footer allocations-cols flex-row-space-between vert-hor-center">
      <div>Totals</div>
      <div></div>
      <div></div>
      <div></div>
      <div></div>
      <div></div>
      <div></div>
      <div>
        <p>{numberWithCommas(roundTo(((checkIfFiltered === 'yes') ? total_cash_collateral : totalCashCollateral), 2))}</p>
      </div>
      <div></div>
      <div></div>
      <div></div>
    </div>
  )
}

/**
 * @method Content
 * @param {object} props {data}
 * @description Returns the content of the page
 * @returns {JSX}
 */

const Content = ({ data, pageTitle, setPagePagination, currentPageFromFlask, totalPagesFromFlask, checkIfFiltered }) => {
  const rootElement = document.getElementById('all-individual-members-page');
  const isAdmin = rootElement.dataset.isAdmin === 'True';
  const [selectedMembers, setSelectedMembers] = React.useState(new Set());

  // Add function to handle bulk approval
  const handleBulkApproval = (approvalType) => {
    if (selectedMembers.size === 0) {
      showNotification('error', 'Please select members to approve', 5);
      return;
    }

    // Show appropriate modal based on approval type
    const modalId = approvalType === 'bm' ? 'bm-approval-modal' : 'hq-approval-modal';
    toggleMemberActionsOverlay(modalId);

    // Update modal content to show it's a bulk action
    const modalContent = $(`#${modalId} .hintBoxIndividualTxt b`);
    modalContent.text(`${selectedMembers.size} members`);

    // Replace the onclick handlers for the approval buttons
    if (approvalType === 'bm') {
      $('#bm_approval_form .btn-primary').off('click').on('click', bulkBmApproval);
    } else {
      $('#hq_approval_form .btn-primary').off('click').on('click', bulkHqApproval);
    }
  };

  // Handler for individual checkbox changes
  const handleCheckboxChange = (memberId) => {
    setSelectedMembers(prev => {
      const newSelected = new Set(prev);
      if (newSelected.has(memberId)) {
        newSelected.delete(memberId);
      } else {
        newSelected.add(memberId);
      }
      return newSelected;
    });
  };

  // Handler for "select all" checkbox
  const handleSelectAll = (event) => {
    if (event.target.checked) {
      setSelectedMembers(new Set(data.map(member => member.id)));
    } else {
      setSelectedMembers(new Set());
    }
  };

  /**
   * @method downloadData
   * @description Downloads the data in csv format
   * @returns {void}
   */
  const downloadData = async () => {
    // all individual members data to download
    let allOrFilteredMembersData = [];
    
    if (checkIfFiltered === 'yes') {
      allOrFilteredMembersData = data;
    } else {
      let res = await fetchData('/api/members/getallindividualmembers');
      if (res.success) {
        allOrFilteredMembersData = res.data['payload'];
      }
    }

    // add to csv
    if (allOrFilteredMembersData.length > 0) {
      const fields = [
        {
          label: 'Creation Date',
          value: `created_at`
        },
        {
          label: 'Name',
          value: `name`,
        },
        {
          label: 'Phone',
          value: `phone`,
        },
        {
          label: 'ID NO',
          value: `id_no`,
        },
        {
          label: 'County',
          value: `county`,
        },
        {
          label: 'Town',
          value: `town`,
        },
        {
          label: 'Village',
          value: `village`,
        },
        {
          label: 'Cash Collateral',
          value: `cash_collateral`,
        },
        {
          label: 'Status',
          value: `active_inactive_status`,
        }
      ];

      parseDataToCSV(allOrFilteredMembersData, fields).then(csv => download(csv, capitalize(pageTitle) || 'Individual members')).catch(err => {
        showNotification('error', err.message, 20);
      });
    }
  }

  /**
   * @method downloadButtonClick
   * @description Downloading the csv file when button clicked
   * @returns {void}
   */
  const downloadButtonClick = () => {
    const downloadBtn = $('#download-btn');
    downloadBtn.off('click');
    downloadBtn.on('click', downloadData);
  }

  React.useEffect(() => {
    downloadButtonClick();
  }, []);

  /**
   * @method bulkBmApproval
   * @description Handles bulk BM approval for selected members
   * @returns {Promise<void>}
   */
  const bulkBmApproval = async () => {
    const approvalId = $('#bm_approval_id').val();

    if (!approvalId) {
      showNotification('error', 'Please select who is approving', 5);
      return;
    }

    try {
      const response = await fetch('/api/members/bulk-bm-approval', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          member_ids: Array.from(selectedMembers),
          approval_id: approvalId
        })
      });

      const data = await response.json();
      if (data.success) {
        showNotification('success', 'Members approved successfully', 5);
        toggleMemberActionsOverlay('bm-approval-modal');
        // Refresh the page to show updated statuses
        window.location.reload();
      } else {
        showNotification('error', data.error || 'Approval failed', 5);
      }
    } catch (error) {
      console.error('Bulk BM approval error:', error);
      showNotification('error', 'An error occurred during approval', 5);
    }
  };

  /**
   * @method bulkHqApproval
   * @description Handles bulk HQ approval for selected members
   * @returns {Promise<void>}
   */
  const bulkHqApproval = async () => {
    const approvalId = $('#hq_approval_id').val();
    const approvalDate = $('#hq_approval_date').val();

    if (!approvalId || !approvalDate) {
      showNotification('error', 'Please fill in all required fields', 5);
      return;
    }

    try {
      const response = await fetch('/api/members/bulk-hq-approval', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          member_ids: Array.from(selectedMembers),
          approval_id: approvalId,
          approval_date: approvalDate
        })
      });

      const data = await response.json();
      if (data.success) {
        showNotification('success', 'Members approved successfully', 5);
        toggleMemberActionsOverlay('hq-approval-modal');
        // Refresh the page to show updated statuses
        window.location.reload();
      } else {
        showNotification('error', data.error || 'Approval failed', 5);
      }
    } catch (error) {
      console.error('Bulk HQ approval error:', error);
      showNotification('error', 'An error occurred during approval', 5);
    }
  };

  return (
    <>
      {isAdmin && selectedMembers.size > 0 && (
        <div className="bulk-actions">
          <button 
            className="btn btn-primary" 
            onClick={() => handleBulkApproval('bm')}
            style={{ marginRight: '10px', color: 'white', backgroundColor: '#ffa500' }}
          >
            <i className="fi fi-rs-checkbox"></i> BM Approve Selected 
          </button>
          <button 
            className="btn btn-primary" 
            onClick={() => handleBulkApproval('hq')}
            style={{ color: 'white', backgroundColor: '#50b955' }}
          >
            <i className="fi fi-rs-checkbox"></i> HQ Approve Selected
          </button>
          <span className="selected-count">
            {selectedMembers.size} members selected
          </span>
        </div>
      )}
      <ContentLoader 
        RowHeader={() => (
          <IndividualMembersRowHeader 
            onSelectAll={handleSelectAll}
            allSelected={data.length > 0 && selectedMembers.size === data.length}
          />
        )}
        RowFooter={RowFooter} 
        Row={(props) => (
          <IndividualMembersRow 
            {...props}
            isSelected={selectedMembers.has(props.data.id)}
            onCheckboxChange={() => handleCheckboxChange(props.data.id)}
          />
        )}
        data={data} 
        pageName='individual members' 
        setPagePagination={setPagePagination} 
        currentPageFromFlask={currentPageFromFlask} 
        totalPagesFromFlask={totalPagesFromFlask} 
        checkIfFiltered={checkIfFiltered} 
        downloadButtonClick={downloadButtonClick}
      />
    </>
  )
}

/**
 * @method IndividualMembersPage
 * @description Returns the members component
 * @returns {JSX}
 */
const IndividualMembersPage = () => {
  return (
    <NewDataLoader 
      Content={Content} 
      url='/api/members/getpaginatedindividualmembers'
    />
  )
}

// All loans page root
const loansPageMainRoot = ReactDOM.createRoot(
  document.getElementById('all-individual-members-page')
);
loansPageMainRoot.render(<IndividualMembersPage />);