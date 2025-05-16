const LoadingSpinner = () => {
    return React.createElement('div', {
        className: 'd-flex justify-content-center align-items-center',
        style: { minHeight: '200px' }
    },
    React.createElement('div', {
        className: 'spinner-border text-primary',
        role: 'status'
    },
    React.createElement('span', {
        className: 'sr-only'
    }, 'Loading...')));
};
