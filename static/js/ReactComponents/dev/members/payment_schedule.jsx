'use strict';

/**
 * @method PaymentsScheduleComponent
 * @description component for displaying payment schedule for loans
 * @returns {ReactComponent}
 */
const PaymentsScheduleComponent = () => {
  // const [url, SetUrl] = useState(sectionUrl);
  const [data, setData] = React.useState([]);
  const [dataLoaded, setDataLoaded] = React.useState(false);
  const [cache, setCache] = React.useState({});
  const [page, setPage] = React.useState(1);

  const fetchData = async (urlToFetch) => {
    if (urlToFetch in cache) {
      return { success: true, data: cache[urlToFetch] };
    }
    try {
      let response = await fetch(urlToFetch);
      let json = await response.json();
      setCache({ ...cache, [urlToFetch]: json });
      return { success: true, data: json };
    } catch (error) {
      showNotification('error', `Error fetching payment schedule data`);
      return { success: false };
    }
  }

  const handleDataFetching = async (urlToFetch) => {
    setDataLoaded(false);
    let res = await fetchData(urlToFetch);
    if (res.success) {
      setData(res.data['payload']);
      setDataLoaded(true);
    }
  }

  React.useEffect(() => {
    (async () => {
      const member_id = $('input[name="member_id"]').val();
      const input_hidden_url = $('input[name="loan_installemnts_url"]').val();
      const url = input_hidden_url !== undefined ? input_hidden_url : `/api/installments/${member_id}`;
      handleDataFetching(url);
    })();
  }, []);

  const installment_constants = {
    '0': 'pending',
    '1': 'partial',
    '2': 'paid',
    '3': 'defaulted'
  }
  
  const data_length = data.length;
  const itemsPerPage = 4;
  let start = (page - 1) * itemsPerPage;
  let end = start + itemsPerPage;
  const totalPages = Math.ceil(data_length / itemsPerPage);

  // round to function takes (n as amount) (digits as decimal places)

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

  return (
    <React.Fragment>
      {dataLoaded ?
        (<React.Fragment>
          {data_length > 0 ?
            (
              <React.Fragment>
                {data.slice(start, end).map((installment, index) => (
                  <div className="entry flex-row-space-between vert-hor-center" key={index} style={{width: '100%'}}>
                    <div>
                      <p className="fs-0-8 semi-bold">Loan ID</p>
                      <p className="fs-0-8 semi-bold">{installment.loan}</p>
                    </div>
                    <div>
                      <p className="fs-0-8 semi-bold">Installments</p>
                      <p className="fs-0-8 semi-bold">
                        {installment.cycle_number}
                        <span className="dull-black"> out of </span>
                        {data_length}
                      </p>
                    </div>
                    <div>
                      <p className="fs-0-8 semi-bold">Expected amount</p>
                      <p className="fs-0-8 semi-bold">Kes {numberWithCommas(roundTo(installment.amount, 2))}</p>
                    </div>
                    <div>
                      <p className="fs-0-8 semi-bold">Amount paid</p>
                      <p className="fs-0-8 semi-bold">Kes {numberWithCommas(roundTo(installment.amount_paid, 2))}</p>
                    </div>
                    <div>
                      <p className="fs-0-8 semi-bold">Remaining amount</p>
                      <p className="fs-0-8 semi-bold">Kes {numberWithCommas(roundTo((installment.amount - installment.amount_paid), 2))}</p>
                    </div>
                    <div>
                      <p className="fs-0-8 semi-bold">Due date</p>
                      <p className="fs-0-8 semi-bold">{dateFromString(installment.due_date)}</p>
                    </div>
                    <div>
                      <p className="fs-0-8 semi-bold">Status</p>
                      <p className="fs-0-8 semi-bold status">
                        <span className={`${installment_constants[installment.status]}`}>
                          {capitalize(installment_constants[installment.status])}
                        </span>
                      </p>
                    </div>
                  </div>
                ))}
                <PaginationButtons page={page} setPage={setPage} totalPages={totalPages} />
              </React.Fragment>
            ) :
            (
              <div className="flex-col-center vert-hor-center" style={{ minHeight: '200px' }}>
                <p>Member doesn't have a loan yet.</p>
              </div>
            )
          }
        </React.Fragment>
        ) : (<DataSpinner height={'250px'} />)}
    </React.Fragment>
  );
}

/**
 * ========================================================
 * Rendering of the components to the respective root elements
 * ========================================================
 */
const paymentScheduleRoot = ReactDOM.createRoot(
  document.getElementById('installments-entries-container')
);
paymentScheduleRoot.render(<PaymentsScheduleComponent />);