function toggleSidebar() {
  const sidebar = document.querySelector('.sec-l');
  const overlay = document.querySelector('.mobile-overlay');
  
  if (sidebar && overlay) {
      sidebar.classList.toggle('open');
      overlay.classList.toggle('active');
  }
}

// Modify the click listener to only close when clicking the overlay specifically
document.addEventListener('click', function(event) {
  const sidebar = document.querySelector('.sec-l');
  const overlay = document.querySelector('.mobile-overlay');
  
  // Only close if clicking the overlay specifically
  if (event.target === overlay && sidebar && overlay) {
      sidebar.classList.remove('open');
      overlay.classList.remove('active');
  }
});

// Add this function to handle view switching
async function switchView(viewType) {
  try {
      const response = await fetch('/api/switch-view', {
          method: 'POST',
          headers: {
              'Content-Type': 'application/json',
          },
          body: JSON.stringify({ view_type: viewType })
      });

      const data = await response.json();
      
      if (response.ok) {
          // Reload the page to reflect new view
          window.location.reload();
      } else {
          // Show error message
          showNotification(data.error || 'Failed to switch view', 'error');
      }
  } catch (error) {
      console.error('Error switching view:', error);
      showNotification('Failed to switch view', 'error');
  }
}

function toggleBranchSelector() {
  const selector = document.getElementById('branchSelector');
  if (selector) {
      selector.style.display = selector.style.display === 'none' ? 'block' : 'none';
  }
}

function selectBranch(branchId, branchName) {
  // Update the view and session
  fetch('/switch_branch', {
      method: 'POST',
      headers: {
          'Content-Type': 'application/json',
      },
      body: JSON.stringify({
          branch_id: branchId,
          branch_name: branchName
      })
  })
  .then(response => response.json())
  .then(data => {
      if (data.success) {
          // Update UI
          const selectedBranch = document.querySelector('.selected-branch');
          if (selectedBranch) {
              selectedBranch.textContent = `(${branchName})`;
          }
          // Close selector
          toggleBranchSelector();
          // Refresh page to show new branch data
          location.reload();
      }
  });
}

// Close branch selector when clicking outside
document.addEventListener('click', function(event) {
  const selector = document.getElementById('branchSelector');
  const viewOption = event.target.closest('.view-option');
  
  if (!viewOption && selector && selector.style.display === 'block') {
      selector.style.display = 'none';
  }
});

function toggleTeamSelector() {
  const selector = document.getElementById('teamSelector');
  if (selector) {
      selector.style.display = selector.style.display === 'none' ? 'block' : 'none';
  }
}

function selectTeam(teamId, teamName) {
  fetch('/switch_team', {
      method: 'POST',
      headers: {
          'Content-Type': 'application/json',
      },
      body: JSON.stringify({
          team_id: teamId,
          team_name: teamName
      })
  })
  .then(response => response.json())
  .then(data => {
      if (data.success) {
          location.reload();
      }
  });
  
  const teamSelector = document.getElementById('teamSelector');
  if (teamSelector) {
      teamSelector.style.display = 'none';
  }
}

// Close team selector when clicking outside
document.addEventListener('click', function(event) {
  const selector = document.getElementById('teamSelector');
  const viewOption = event.target.closest('.view-option');
  
  if (!viewOption && selector && selector.style.display === 'block') {
      selector.style.display = 'none';
  }
});

