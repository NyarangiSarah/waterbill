/**
 * @method getName
 * @param {string} name
 * @description Returns the first two words of the name
 * @returns {string}
 */
const getName = name => {
  const names = name.split(' ');
  return capitalize(names.slice(0, 2).join(' '));
};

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
};

/**
 * @method RowHeader
 * @description Returns the header of the table
 * @returns {JSX}
 */
const IndividualMembersRowHeader = () => {
  return /*#__PURE__*/React.createElement("div", {
    className: "row-header loans-cols flex-row-space-between vert-hor-center sticky",
    style: {
      top: '52px'
    }
  }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "Name")), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "Phone")), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "Id No.")), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "County")), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "Town")), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "Village")), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "Cash Collateral")), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, "Status")));
};

/**
 * @method Row
 * @param {object} loan
 * @description Returns the constructed row of the table
 * @returns {JSX}
 */
const IndividualMembersRow = ({
  data
}) => {
  return /*#__PURE__*/React.createElement("div", {
    className: "row loans-cols flex-row-space-between vert-hor-center"
  }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, getName(data.group_member.name))), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, /*#__PURE__*/React.createElement("a", {
    href: `/members/individual/${data.group_member.id}`,
    style: {
      color: 'var(--secondary-color)',
      textDecoration: 'underline dotted'
    }
  }, data.group_member.phone))), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, /*#__PURE__*/React.createElement("a", {
    href: `/members/individual/${data.group_member.id}`,
    style: {
      color: 'var(--secondary-color)',
      textDecoration: 'underline dotted'
    }
  }, data.group_member.id_no))), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, data.group_member.county)), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, data.group_member.town)), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, data.group_member.village)), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, numberWithCommas(roundTo(data.cash_collateral, 2)))), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", {
    className: data.active_inactive_status === 'active' ? 'active' : 'pending'
  }, data.active_inactive_status === 'active' ? 'Active' : 'Pending')));
};

/**
 * @method RowFooter
 * @description Returns the footer of the table with total amounts
 * @returns {JSX}
 */
const RowFooter = ({
  data
}) => {
  const total_cash_collateral = data.reduce((acc, curr) => acc + curr.cash_collateral, 0);
  return /*#__PURE__*/React.createElement("div", {
    className: "row-footer loans-cols flex-row-space-between vert-hor-center"
  }, /*#__PURE__*/React.createElement("div", null, "Totals"), /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("div", null), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", null, numberWithCommas(roundTo(total_cash_collateral, 2)))), /*#__PURE__*/React.createElement("div", null));
};

/**
 * @method Content
 * @param {object} props {data}
 * @description Returns the content of the page
 * @returns {JSX}
 */
const Content = ({
  data,
  pageTitle
}) => {
  /**
   * @method downloadData
   * @description Downloads the data in csv format
   * @returns {void}
   */
  const downloadData = () => {
    const fields = [{
      label: 'Name',
      value: `group_member.name`
    }, {
      label: 'Phone',
      value: `group_member.phone`
    }, {
      label: 'ID NO',
      value: `group_member.id_no`
    }, {
      label: 'County',
      value: `group_member.county`
    }, {
      label: 'Town',
      value: `group_member.town`
    }, {
      label: 'Village',
      value: `group_member.village`
    }, {
      label: 'Cash Collateral',
      value: `group_member.cash_collateral`
    }, {
      label: 'Cash Collateral',
      value: `group_member.active_inactive_status`
    }];
    parseDataToCSV(data, fields).then(csv => download(csv, capitalize(pageTitle) || 'Individual members')).catch(err => {
      showNotification('error', err.message, 20);
    });
  };

  /**
   * @method downloadButtonClick
   * @description Downloading the csv file when button clicked
   * @returns {void}
   */
  const downloadButtonClick = () => {
    const downloadBtn = $('#download-btn');
    downloadBtn.off('click');
    downloadBtn.on('click', downloadData);
  };
  React.useEffect(() => {
    downloadButtonClick();
  }, []);
  return /*#__PURE__*/React.createElement(ContentLoader, {
    RowHeader: IndividualMembersRowHeader,
    RowFooter: RowFooter,
    Row: IndividualMembersRow,
    data: data,
    pageName: "individual members"
  });
};

/**
 * @method IndividualMembersPage
 * @description Returns the members component
 * @returns {JSX}
 */
const IndividualMembersPage = () => {
  return /*#__PURE__*/React.createElement(DataLoader, {
    Content: Content,
    url: "/api/getallindividualmembers"
  });
};

// All loans page root
const loansPageMainRoot = ReactDOM.createRoot(document.getElementById('all-individual-members-page'));
loansPageMainRoot.render( /*#__PURE__*/React.createElement(IndividualMembersPage, null));