/**
 * @method Transfer
 * @param {object} props {current_member_id - The current member id, current_member_name - The name of the current member}
 * @description Component to render the transfer collateral page
 * @return {JSX} - The JSX to render
 */
const Transfer = ({ current_member_id, current_member_name }) => {
  const useState = React.useState;
  const [data, setData] = useState([]);
  const [dataLoaded, setDataLoaded] = useState(false);
  const [cache, setCache] = useState({});

  /**
   * @method fetchData
   * @description fetch data from server
   * @param {string} urlToFetch
   * @returns {Promise}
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
      showNotification('error', `Error fetching payment schedule data`);
      return { success: false };
    }
  }

  /**
   * @method handleDataFetching
   * @description call fetchData and set data to state
   * @param {string} urlToFetch
   * @returns {Promise}
   */
  const handleDataFetching = async (urlToFetch) => {
    setDataLoaded(false);
    let res = await fetchData(urlToFetch);
    if (res.success) {
      setData(res.data['payload']);
      setDataLoaded(true);
    }
  }

  /**
   * @method setMemberB
   * @description set member B
   * @param {Object} member - member object
   * @returns {void}
   */
  const setMemberB = (member) => {
    const input = $('input[name="member_2_transfer_input"]');
    input.val(capitalize(member.name));
    // set data id with member id
    $(input).data('id', member.id);
  }

  /**
   * @method toggleSearchOverlay
   * @description toggle search overlay
   * @returns {void}
   */
  const toggleSearchOverlay = () => {
    $('.member-search-overlay').toggleClass('hidden');
  }

  /**
   * @method processUseCollateralTransfer
   * @description send request to server to transfer collateral
   * @param {Element} el - the element that triggered the event
   * @returns {Promise}
   */
  const processUseCollateralTransfer = (el) => {
    const form = $('#process-collateral-transfer-form');
    const data = form.serializeArray();

    if (validData(data, form)) {
      const url = `/api/use_collateral/transfer/${current_member_id}`;
      const memberBInput = $(form).find('input[name="member_2_transfer_input"]');
      const memberBId = memberBInput.data('id');
      const amount_input = $(form).find('input[name="use_collateral_transfer_amount"]');
      const amount = parseInt(amount_input.val());

      if (memberBId === current_member_id) {
        memberBInput.addClass('input-error');
        showNotification('error', `You cannot transfer cash collateral to yourself`);
        return;
      }
      // find in data where name matches memberBInput and update value
      const memberB = data.find(member => member.name === 'member_2_transfer_input');
      memberB.value = memberBId;


      if (amount < 100) {
        amount_input.addClass('input-error');
        showNotification('error', `Amount must be greater than 100`);
        return;
      }
      const initial_text = $(el).html();
      $(el).html('Processing transfer ...').prop('disabled', true).addClass('disabled');
      sendRequest(url, data, 'POST').then((message) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        showNotification('success', message, 10);
        setTimeout(() => {
          window.location.reload();
        }, 2000);
      }).catch((err) => {
        $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
        showNotification('error', err, 30);
      });

    } else {
      showNotification('error', `Error. Fill out all fields and try again.`);
    }
  }

  useEffect(() => {
    (async () => {
      handleDataFetching(`/api/members`);
    })();
  }, []);

  return (
    <React.Fragment>
      <MemberSearchOverlay members={data} setMemberB={setMemberB} />
      <p className="fs-0-8 dull-black">
        Use this function to transfer cash collateral amount
        to another member. After this action member can still remain in the group.
      </p>

      <form id="process-collateral-transfer-form" method="post" style={{ marginTop: '40px' }}>
        <div className="flex-row-left vert-hor-center">
          <div className="vertical-line"></div>
          <div className="containers">
            {/* Member A */}
            <div style={{ marginBottom: '30px' }}>
              <p className="indicator fs-0-8 dull-black" style={{ margin: 0 }}>From member</p>
              <div className="member flex-row-left vert-hor-center">
                <div className="icon flex-col-center vert-hor-center">
                  <i className="fi fi-rs-man-head"></i>
                </div>
                <div className="details">{capitalize(current_member_name)}</div>
              </div>
            </div>

            {/* Member B */}
            <div>
              <p className="indicator fs-0-8 dull-black" style={{ margin: 0 }}>To member</p>
              <div className="member member-2 flex-row-left vert-hor-center">
                <div className="icon flex-col-center vert-hor-center">
                  <i className="fi fi-rs-man-head"></i>
                </div>
                <div className="details" style={{ width: 'calc(100% - 60px)' }}>
                  <input className="cursor-pointer" onClick={toggleSearchOverlay} type="text"
                    placeholder="Pick member to transfer to" name="member_2_transfer_input" />
                </div>
              </div>
            </div>
          </div>
        </div>
        <div className="inputs-containers">
          <div className="flex-col-left input-container">
            <label>Enter amount to send</label>
            <input type="number" name="use_collateral_transfer_amount" required />
            <p className="error-txt hide"></p>
          </div>
        </div>
        <div className="button flex-row-right">
          <button className="btn btn-primary" type="button" onClick={(e) => processUseCollateralTransfer(e.currentTarget)}>
            <i className="fi fi-rs-arrow-from-left"></i> Transfer collateral
          </button>
        </div>
      </form>
    </React.Fragment>
  )
}

// Cash collateral use for transfer root
const useCashCollateralTransferRoot = ReactDOM.createRoot(
  document.getElementById('use-collateral-transfer')
);

// Open component with memberA id as default prop
const memberID = $('input[name="member_id"]').val();
const memberName = $('input[name="member_name"]').val();

useCashCollateralTransferRoot.render(<Transfer current_member_id={memberID} current_member_name={memberName} />);
