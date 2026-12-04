const revenueOutput = document.querySelector('#pilot-revenue');

for (const rate of document.querySelectorAll('input[name="return-rate"]')) {
  rate.addEventListener('change', () => {
    const revenue = 472 * Number(rate.value) / 100 * 5100;
    revenueOutput.value = `${Math.round(revenue / 1000)} тыс. ₽`;
  });
}
