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
  const IndividualMembersRowHeader = () => {
    return (
      <div className="row-header allocations-cols flex-row-space-between vert-hor-center sticky" style={{ top: '52px' }}>
        <div>
          <p>First loan disbursal date</p>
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
          <p>Branch</p>
        </div>
        <div>
          <p>Team</p>
        </div>
        <div>
          <p>Expected fee</p>
        </div>
        <div>
          <p>Paid fee</p>
        </div>
        <div>
          <p>Balance</p>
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
  const IndividualMembersRow = ({ data }) => {
    return (
      <div className="row allocations-cols flex-row-space-between vert-hor-center">
        <div>
          <p>{new Date(data.disbursed_at).toISOString().slice(0, 10).split("-").reverse().join("/")}</p>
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
          <p>{data.branch.name}</p>
        </div>
        <div>
          <p>{data.team}</p>
        </div>
        <div>
          <p>{numberWithCommas(data.expected_membership_fee)}</p>
        </div>
        <div>
          <p>{numberWithCommas(data.paid_membership_fee)}</p>
        </div>
        <div>
          <p>{numberWithCommas(data.expected_membership_fee - data.paid_membership_fee)}</p>
        </div>
      </div>
    )
  }
  
/**
 * @method RowFooter
 * @description Returns the footer of the table with total amounts
 * @returns {JSX}
 */
const RowFooter = ({ data }) => {
  const total_expected_amount = data.reduce((acc, curr) => acc + curr.expected_membership_fee, 0);
  const total_amount_paid = data.reduce((acc, curr) => acc + curr.paid_membership_fee, 0);
  const balance = (total_expected_amount - total_amount_paid);

  return (
    <div className="row-footer allocations-cols flex-row-space-between vert-hor-center">
      <div>Totals</div>
      <div></div>
      <div></div>
      <div></div>
      <div>
        <p>{numberWithCommas(total_expected_amount)}</p>
      </div>
      <div>
        <p>{numberWithCommas(total_amount_paid)}</p>
      </div>
      <div>
        <p>{numberWithCommas(balance)}</p>
      </div>
    </div>
  )
}
  
  /**
   * @method Content
   * @param {object} props {data}
   * @description Returns the content of the page
   * @returns {JSX}
   */
  
  const Content = ({ data, pageTitle }) => {
    /**
     * @method downloadData
     * @description Downloads the data in csv format
     * @returns {void}
     */
    const downloadData = async () => {
      // add to csv
        const fields = [
          {
            label: 'First Loan Disbursal Date',
            value: `disbursed_at`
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
            label: 'Expected Joining Fee',
            value: `expected_membership_fee`,
          },
          {
            label: 'Paid Joining Fee',
            value: `paid_membership_fee`,
          },
          {
            label: 'Status',
            value: `active_inactive_status`,
          }
        ];

        parseDataToCSV(data, fields).then(csv => download(csv, capitalize(pageTitle) || 'Individual members joinin fee')).catch(err => {
          showNotification('error', err.message, 20);
        });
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
  
    return (
      <ContentLoader 
        RowHeader={IndividualMembersRowHeader} 
        RowFooter={RowFooter} 
        Row={IndividualMembersRow} 
        data={data} 
        pageName='individual members joining fee' 
      />
    )
  }
  
  /**
   * @method IndividualMembersJoiningfeePage
   * @description Returns the members component
   * @returns {JSX}
   */
  const IndividualMembersJoiningfeePage = () => {
    return (
      <DataLoader 
        Content={Content} 
        url='/api/members/joiningfee'
      />
    )
  }
  
  // All loans page root
  const loansPageMainRoot = ReactDOM.createRoot(
    document.getElementById('all-individual-members-joininfee-page')
  );
  loansPageMainRoot.render(<IndividualMembersJoiningfeePage />);