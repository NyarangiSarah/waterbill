'use strict';

const useState = React.useState;
const useEffect = React.useEffect;

/**
 * @method DisbursementCollectionTemplateComponent
 * @description DisbursementCollectionTemplateComponent component for the disbursements and collections pages
 * @returns {ReactComponent}
 */
const DisbursementCollectionTemplateComponent = ({ baseSection, sectionUrl }) => {
  const [data, setData] = useState([]);
  const [dataLoaded, setDataLoaded] = useState(false);
  const [cache, setCache] = useState({});
  const [dateStrings, setDateStrings] = useState({});
  const [section, setSection] = useState('today');
  const urls = {
    'disbursements': `/loans?title=Disbursements-${section}&status=3|4|5&status_retrieval=status&disbursed_at=${dateStrings[section]}&disbursed_at_retrieval=disbursed_at`,
    'collections': `/allocations?title=Collections-${section}&payment_status=true&payment_status_retrieval=is_allocated&payment_date=${dateStrings[section]}&payment_date_retrieval=payment_date&allocation_type=0|2|3|4|5|6|7&allocation_type_retrieval=allocation_type`
  }

  /**
   * @method fetchData
   * @description fetch data from url or from cache
   * @param {String} urlToFetch url to fetch data
   * @returns {void}
   */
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
      showNotification('error', `Error fetching ${baseSection} data`);
      return { success: false };
    }
  }

  /**
   * @method handleDataFetching
   * @description fetches data from url
   * @param {String} urlToFetch url to fetch the data
   * @returns {void}
   */
  const handleDataFetching = async (urlToFetch = sectionUrl) => {
    setDataLoaded(false);
    let res = await fetchData(urlToFetch);
    if (res.success) {
      setData(res.data['payload']);
      setDataLoaded(true);
    }
  }

  useEffect(() => {
    const root = $('#disbursements') || $('#collections');
    const today = root.data('today');
    const wtd = root.data('wtd');
    const mtd = root.data('mtd');
    setDateStrings({ ...dateStrings, today, wtd, mtd });
    (async () => {
      handleDataFetching();
    })();
  }, []);

  /**
   * @method totalAmnt
   * @param {Array} array - The array containing the data to generate total amounts
   * @returns {void}
   */
  const totalAmnt = (array) => {
    const amount = array.reduce((acc, curr) => {
      return acc + curr.amount;
    }, 0);
    return amount;
  }

  /**
   * @method changeActive
   * @description changes the active content section with it's data
   * @param {Element} e - The element being clicked
   * @param {String} url - The url to fetch the data
   * @param {String} newSection - The section for data, i.e today, wtd, mtd
   * @returns {void}
   */
  const changeActive = (e, url, newSection = 'today') => {
    const target = e.currentTarget;
    const parent = target.parentElement;
    const children = parent.children;
    for (const child of children) {
      if (child === target) {
        child.classList.add('active');
      } else {
        child.classList.remove('active');
      }
    }
    handleDataFetching(url || sectionUrl);
    setSection(newSection);
  }

  const data_length = Object.keys(data).length;
  const per_div = data_length > 4 ? data_length / 2 : data_length;

  return (
    <React.Fragment>
      <div className="date-nav flex-row-left vert-hor-center">
        <div className="icon">
          <i className="fi fi-rs-calendar"></i>
        </div>
        <div className="active" onClick={(e) => changeActive(e, sectionUrl, 'today')}>
          <p>Today</p>
        </div>
        <div onClick={(e) => changeActive(e, `/api/${baseSection}/wtd`, 'wtd')}>
          <p>Week to date</p>
        </div>
        <div onClick={(e) => changeActive(e, `/api/${baseSection}/mtd`, 'mtd')}>
          <p>Month to date</p>
        </div>
      </div>
      {dataLoaded ?
        (<React.Fragment>
          {data_length > 0 ?
            (<div className="content flex-row-left" style={{ minHeight: '150px' }}>
              <div className="div-l">
                {Object.entries(data).slice(0, per_div).map((item, index) => (
                  <a href={`${urls[baseSection]}&branch=${item[1][0]['branch']['id']}&branch_retrieval=branch.id`}>
                    {/* {console.log(item)} */}
                    <div className="entry flex-row-left vert-hor-center" key={index}>
                      <div className="icon">
                        <i className="fi fi-rs-building"></i>
                      </div>
                      <p className="branch">{item[0]}</p>
                      <p className="amount">{numberWithCommas(totalAmnt(item[1]))}</p>
                    </div>
                  </a>
                ))}
              </div>
              <div className="div-r">
                {Object.entries(data).slice(per_div).map((item, index) => (
                  <a href={`${urls[baseSection]}&branch=${item[1][0]['branch']['id']}&branch_retrieval=branch.id`}>
                    <div className="entry flex-row-left vert-hor-center" key={index}>
                      <div className="icon">
                        <i className="fi fi-rs-building"></i>
                      </div>
                      <p className="branch">{item[0]}</p>
                      <p className="amount">{numberWithCommas(totalAmnt(item[1]))}</p>
                    </div>
                  </a>
                ))}
              </div>
            </div>) :
            (
              <div className="flex-col-center vert-hor-center" style={{ minHeight: '200px' }}>
                <p>No {baseSection} data found.</p>
              </div>
            )
          }
        </React.Fragment>
        ) : (<DataSpinner height={'250px'} />)}
    </React.Fragment>
  );
}


/**
 * @method Disbursements
 * @description Disbursements component for the disbursements page
 * @return {ReactComponent}
 */
const Disbursements = () => {
  // return (<DisbursementCollectionTemplateComponent baseSection="disbursements" sectionUrl="/api/disbursements/today" />);
}

/**
 * @method Collections
 * @description Collections component for the collections page
 * @returns {ReactComponent}
 */
const Collections = () => {
  // return (<DisbursementCollectionTemplateComponent baseSection="collections" sectionUrl="/api/collections/today" />);
}

/**
 * ========================================================
 * Rendering of the components to the respective root elements
 * ========================================================
 */

// Disbursements root
const disbursementsRoot = ReactDOM.createRoot(
  document.getElementById('disbursements')
);
disbursementsRoot.render(<Disbursements />);

// Collections root
const collectionsRoot = ReactDOM.createRoot(
  document.getElementById('collections')
);
collectionsRoot.render(<Collections />);
