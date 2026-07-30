/**
 * WEB-BASED FILE TRACKING SYSTEM - CORE JAVASCRIPT
 * Handles mobile sidebar, alert timeouts, and interactive transfer confirmation modals.
 */

document.addEventListener('DOMContentLoaded', () => {
    // 1. Mobile Sidebar Burger Menu Toggle
    const burgerMenu = document.getElementById('burger-menu');
    const sidebar = document.getElementById('sidebar');

    if (burgerMenu && sidebar) {
        burgerMenu.addEventListener('click', (e) => {
            sidebar.classList.toggle('open');
            e.stopPropagation();
        });

        // Close sidebar when clicking outside of it on mobile
        document.addEventListener('click', (e) => {
            if (sidebar.classList.contains('open') && !sidebar.contains(e.target) && e.target !== burgerMenu) {
                sidebar.classList.remove('open');
            }
        });
    }

    // 2. Alert Dismissal with Smooth Fade Out
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        // Close button click listener
        const closeBtn = alert.querySelector('.alert-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', () => {
                dismissAlert(alert);
            });
        }

        // Auto-dismiss alert notifications after 5 seconds
        setTimeout(() => {
            dismissAlert(alert);
        }, 5000);
    });

    function dismissAlert(alert) {
        alert.style.transition = 'opacity 0.5s ease, transform 0.5s ease, margin-top 0.5s ease';
        alert.style.opacity = '0';
        alert.style.transform = 'translateX(50px)';
        
        setTimeout(() => {
            alert.remove();
        }, 5000);
    }

    // 3. Confirm Custody Transfer / File Receipt
    const confirmButtons = document.querySelectorAll('[data-confirm]');
    confirmButtons.forEach(button => {
        button.addEventListener('click', (e) => {
            const message = button.getAttribute('data-confirm') || "Are you sure you want to perform this action?";
            if (!confirm(message)) {
                e.preventDefault();
            }
        });
    });

    // 4. Dynamic Interactive Department Selection (Registration Form)
    // Helps update registration so the select dropdown updates dynamically.
    const schoolSelect = document.getElementById('school_select');
    const deptSelect = document.getElementById('dept_select') || document.getElementById('department');

    const staffSelect = document.getElementById('staff_select');

    if (schoolSelect && deptSelect) {
        schoolSelect.addEventListener('change', () => {
            const selectedSchool = schoolSelect.value;
            const options = deptSelect.querySelectorAll('option');
            
            let firstVisible = null;
            options.forEach(opt => {
                const parentSchool = opt.getAttribute('data-school');
                if (!selectedSchool || !parentSchool || parentSchool === selectedSchool) {
                    opt.style.display = 'block';
                    if (!firstVisible && opt.value) firstVisible = opt.value;
                } else {
                    opt.style.display = 'none';
                }
            });

            if (firstVisible) {
                deptSelect.value = firstVisible;
                deptSelect.dispatchEvent(new Event('change'));
            }
        });
    }

    if (deptSelect && staffSelect) {
        const allStaffOptions = Array.from(staffSelect.querySelectorAll('option'));
        deptSelect.addEventListener('change', () => {
            const selectedDept = deptSelect.value;
            let firstVisible = null;

            allStaffOptions.forEach(option => {
                const optionDept = option.getAttribute('data-department');
                if (!option.value) {
                    option.style.display = 'block';
                    return;
                }
                if (!selectedDept || optionDept === selectedDept) {
                    option.style.display = 'block';
                    if (!firstVisible) firstVisible = option.value;
                } else {
                    option.style.display = 'none';
                }
            });

            if (firstVisible) {
                staffSelect.value = firstVisible;
            }
        });
    }
});
