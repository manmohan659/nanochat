const {test}=require('node:test');
const assert=require('node:assert/strict');
const {calendarBounds, instant, clientClock}=require(process.argv[2]);
test('calendar boundaries use midnight instead of 24-hour subtraction',()=>{
  process.env.TZ='America/New_York';
  const spring=calendarBounds(new Date('2026-03-09T12:00:00Z'));
  const autumn=calendarBounds(new Date('2026-11-02T12:00:00Z'));
  assert.equal(spring.today-spring.yesterday,23*3600000);
  assert.equal(autumn.today-autumn.yesterday,25*3600000);
  assert.equal(new Date(spring.week).getHours(),0);
  assert.equal(new Date(autumn.week).getHours(),0);
});
test('a naive UTC timestamp and an explicit offset identify the same instant',()=>{
  process.env.TZ='Asia/Kolkata';
  const midnight=instant('2027-01-01T00:00:00+05:30');
  assert.equal(midnight,instant('2026-12-31T18:30:00'));
  assert.equal(midnight,instant('2026-12-31T18:30:00Z'));
  assert.equal(calendarBounds(new Date(midnight)).today,midnight);
  assert.equal(calendarBounds(new Date(midnight-1)).tomorrow,midnight);
  assert.match(clientClock().time_zone,/Asia\/(Kolkata|Calcutta)/);
});
