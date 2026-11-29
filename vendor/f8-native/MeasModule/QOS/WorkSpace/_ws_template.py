# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

workspace_template = {
    'Name': 'template',
    'UManager': {
        'is_server': False,
        'server_name': 'UM',
        'server_addr': ('127.0.0.1', 60001),
        'use_redis_backend': False,
        'um_table': {
            'addr_table': {
                'DAT1': ('VirtualDevice', 'TCPIP0::192.168.1.11'),
                'DAT2': ('VirtualDevice', 'TCPIP0::192.168.1.12'),
                'DC1': ('VirtualDevice', 'TCPIP0::192.168.1.21'),
                'DC2': ('VirtualDevice', 'TCPIP0::192.168.1.22'),
                'PGAWG1': ('VirtualDevice', 'TCPIP0::192.168.1.51'),
                'PGAWG2': ('VirtualDevice', 'TCPIP0::192.168.1.52'),
                'PGAWG3': ('VirtualDevice', 'TCPIP0::192.168.1.53'),
                'PGAWG4': ('VirtualDevice', 'TCPIP0::192.168.1.54'),
                'PGAWG5': ('VirtualDevice', 'TCPIP0::192.168.1.55'),
                'PGAWG6': ('VirtualDevice', 'TCPIP0::192.168.1.56'),
                'ATS': ('VirtualDevice', 'ATS9870::SYSTEM1::1::INSTR'),
                'MW1': ('VirtualDevice', 'TCPIP0::192.168.1.57'),
                'MW2': ('VirtualDevice', 'TCPIP0::192.168.1.58'),
            },
            'ch_table': {
                'DAT': {
                    'CH1': ('DAT1', 1),
                    'CH2': ('DAT2', 1),
                },
                'DC': {
                    'CH1': ('DC1', 1),
                    'CH2': ('DC2', 1),
                },
                'MW': {
                    'CH1': ('MW1', 1),  # Readout LO
                    'CH2': ('MW2', 1),   # drive LO
                },
                'AWG': {
                    'CH1': ('PGAWG3', 1),  # Q4,Q5 drive Q
                    'CH2': ('PGAWG3', 2),  # Q4,Q5 drive I
                    'CH3': ('PGAWG3', 3),  # Q6,Q7 drive Q
                    'CH4': ('PGAWG3', 4),  # Q6,Q7 drive I
                    'CH5': ('PGAWG4', 1),  # Q8,Q9 drive Q
                    'CH6': ('PGAWG4', 2),  # Q8,Q9 drive I
                    'CH7': ('PGAWG4', 3),  # Q10 drive Q
                    'CH8': ('PGAWG4', 4),  # Q10 drive I

                    'CH9': ('PGAWG1', 1),  # Q4 flux
                    'CH10': ('PGAWG1', 2),  # Q5 flux
                    'CH11': ('PGAWG1', 3),  # Q6 flux
                    'CH12': ('PGAWG1', 4),  # Q7 flux
                    'CH13': ('PGAWG2', 1),  # Q8 flux
                    'CH14': ('PGAWG2', 2),  # Q9 flux
                    'CH15': ('PGAWG2', 3),  # Q10 flux

                    'CH16': ('PGAWG5', 1),  # readout Q
                    'CH17': ('PGAWG5', 2),  # readout I
                },
                'ADC': {
                    'CH1': ('ATS', 1),  # 采集卡
                },
            },
        },
    },
}
