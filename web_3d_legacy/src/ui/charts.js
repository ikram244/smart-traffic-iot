import Chart from 'chart.js/auto';
export function createCharts(queueCanvas,waitCanvas){const common={responsive:true,animation:false,plugins:{legend:{labels:{color:'#d7e0ed'}}},scales:{x:{ticks:{color:'#9eacbf'},grid:{color:'#303b4b'}},y:{beginAtZero:true,ticks:{color:'#9eacbf'},grid:{color:'#303b4b'}}}};
 const queue=new Chart(queueCanvas,{type:'line',data:{labels:[],datasets:[{label:'Road 1 queue',data:[],borderColor:'#4da3ff',tension:.25},{label:'Road 2 queue',data:[],borderColor:'#f5b942',tension:.25}]},options:structuredClone(common)});
 const wait=new Chart(waitCanvas,{type:'bar',data:{labels:['Fixed-time','Adaptive'],datasets:[{label:'Average waiting (s)',data:[0,0],backgroundColor:['#7d8796','#39b878']}]},options:structuredClone(common)});
 return {queue,wait,addQueue(t,q1,q2){queue.data.labels.push(t);queue.data.datasets[0].data.push(q1);queue.data.datasets[1].data.push(q2);if(queue.data.labels.length>40){queue.data.labels.shift();queue.data.datasets.forEach(d=>d.data.shift());}queue.update('none');},setComparison(fixed,adaptive){wait.data.datasets[0].data=[fixed,adaptive];wait.update('none');},destroy(){queue.destroy();wait.destroy();}};
}
